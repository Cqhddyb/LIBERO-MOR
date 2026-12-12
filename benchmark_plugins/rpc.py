"""Local child-process policy bridge, isolating incompatible model dependencies.

Only a private inherited socketpair is used. NumPy arrays travel as bytes to
support different NumPy/Python versions without sharing their pickle internals.
"""
from __future__ import annotations

import argparse
import ctypes
import importlib
import json
from multiprocessing.connection import Connection
import os
from pathlib import Path
import random
import signal
import socket
import subprocess
import traceback

import numpy as np

from .common import action7


def pack(value):
    if isinstance(value, np.ndarray):
        if value.dtype.hasobject:
            raise TypeError("Object arrays cannot cross the policy boundary")
        return {"__array__": True, "shape": value.shape,
                "dtype": value.dtype.str, "data": value.tobytes()}
    if isinstance(value, dict):
        return {key: pack(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [pack(item) for item in value]
    if isinstance(value, np.generic):
        return value.item()
    return value


def unpack(value):
    if isinstance(value, dict) and value.get("__array__") is True:
        return np.frombuffer(value["data"], dtype=value["dtype"]).reshape(value["shape"]).copy()
    if isinstance(value, dict):
        return {key: unpack(item) for key, item in value.items()}
    if isinstance(value, list):
        return [unpack(item) for item in value]
    return value


class IsolatedPolicy:
    def __init__(self, checkpoint_path, *, python, target, runtime_env=None,
                 adapter_kwargs=None, timeout=900):
        self.timeout = timeout
        self.process = None
        self.connection = None
        self._probe_enabled = False
        self.last_diagnostics: dict = {}
        parent, child = socket.socketpair()
        self.connection = Connection(parent.detach())
        env = dict(os.environ)
        env.update(runtime_env or {})
        command = [str(python), "-u", "-m", "benchmark_plugins.rpc",
                   "--fd", str(child.fileno()), "--parent", str(os.getpid())]
        try:
            self.process = subprocess.Popen(command, env=env, pass_fds=(child.fileno(),),
                                            cwd=Path(__file__).resolve().parents[1])
            child.close()
            self.connection.send({"target": target, "kwargs": {
                **(adapter_kwargs or {}), "checkpoint_path": checkpoint_path}})
            self.metadata = self._receive()
            print("ISOLATED_POLICY_READY " + json.dumps(self.metadata), flush=True)
        except BaseException:
            child.close()
            self.close()
            raise

    def _receive(self):
        if not self.connection.poll(self.timeout):
            raise TimeoutError(f"Policy worker did not reply within {self.timeout}s")
        response = self.connection.recv()
        if "error" in response:
            raise RuntimeError("Isolated policy failure:\n" + response["error"])
        return unpack(response["value"])

    def _request(self, message):
        self.connection.send(pack(message))
        return self._receive()

    def reset(self):
        # evaluate_vla seeds NumPy by paired cell immediately before reset().
        # Carry that deterministic stream into every isolated model runtime.
        seed = int(np.random.randint(0, 2**32, dtype=np.uint32))
        self._request({"method": "reset", "seed": seed})

    def set_probe_config(self, cutpoints=None, gauge_spec=None):
        self._probe_enabled = bool(cutpoints) or (gauge_spec is not None)
        self._request({
            "method": "set_probe_config",
            "cutpoints": list(cutpoints) if cutpoints is not None else None,
            "gauge_spec": gauge_spec,
        })

    def predict(self, observation, language_instruction, robot_state):
        reply = self._request({"method": "predict", "observation": observation,
                               "language": language_instruction, "state": robot_state})
        if isinstance(reply, dict) and "action" in reply:
            diag = reply.get("diagnostics")
            if isinstance(diag, dict):
                self.last_diagnostics = dict(diag)
            if "probe_features" in reply:
                self.last_diagnostics["probe_features"] = reply["probe_features"]
            return action7(reply["action"])
        return action7(reply)

    def close(self):
        if self.connection is not None:
            self.connection.close()
            self.connection = None
        if self.process is not None:
            try:
                self.process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.process.terminate()
                try:
                    self.process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    self.process.kill()
                    self.process.wait()
            self.process = None


def worker(fd, parent_pid):
    # Do not leave a GPU model behind if its evaluator is killed.
    ctypes.CDLL(None).prctl(1, signal.SIGTERM)
    if os.getppid() != parent_pid:
        return 1
    connection = Connection(fd)
    policy = None
    try:
        config = connection.recv()
        module, name = config["target"].split(":", 1)
        policy = getattr(importlib.import_module(module), name)(**config["kwargs"])
        connection.send({"value": pack(getattr(policy, "metadata", {}))})
        probe_hook_mgr = None
        gauge_hook = None
        probe_enabled = False

        def _clear_probes():
            nonlocal probe_hook_mgr, gauge_hook, probe_enabled
            if gauge_hook is not None:
                gauge_hook.detach()
                gauge_hook = None
            if probe_hook_mgr is not None:
                probe_hook_mgr.detach()
                probe_hook_mgr = None
            probe_enabled = False

        while True:
            message = unpack(connection.recv())
            if message["method"] == "reset":
                seed = message["seed"]
                random.seed(seed)
                np.random.seed(seed)
                # Octo runs without importing PyTorch into its JAX process.
                import sys
                if "torch" in sys.modules:
                    sys.modules["torch"].manual_seed(seed)
                if hasattr(policy, "set_seed"):
                    policy.set_seed(seed)
                policy.reset()
                result = None
            elif message["method"] == "set_probe_config":
                _clear_probes()
                cutpoints = message.get("cutpoints")
                gauge_spec = message.get("gauge_spec")
                if cutpoints or gauge_spec is not None:
                    from vla_diag_layer3.hooks_torch import (
                        CutpointHookManager,
                        GaugeInjectionHook,
                        deserialize_gauge_spec,
                        normalize_cutpoint_name,
                        resolve_probe_modules,
                    )
                    all_mods = resolve_probe_modules(policy)
                    if cutpoints:
                        req = {normalize_cutpoint_name(str(c)) for c in cutpoints}
                        selected = {k: v for k, v in all_mods.items() if k in req} or all_mods
                        if selected:
                            probe_hook_mgr = CutpointHookManager(selected).attach()
                    if gauge_spec is not None:
                        canon_cp, gmap, gmode = deserialize_gauge_spec(gauge_spec)
                        if canon_cp not in all_mods:
                            raise RuntimeError(f"Worker missing gauge cutpoint {canon_cp!r}")
                        gauge_hook = GaugeInjectionHook(all_mods[canon_cp], gmap, mode=gmode).attach()
                    probe_enabled = True
                result = {"probe_enabled": probe_enabled}
            elif message["method"] == "predict":
                if probe_hook_mgr is not None:
                    probe_hook_mgr.pop_step()
                action = policy.predict(message["observation"], message["language"], message["state"])
                if probe_enabled:
                    feats = probe_hook_mgr.pop_step() if probe_hook_mgr is not None else {}
                    diag = getattr(policy, "last_diagnostics", None)
                    result = {
                        "action": action,
                        "probe_features": feats,
                        "diagnostics": dict(diag) if isinstance(diag, dict) else {},
                    }
                else:
                    result = action
            else:
                raise ValueError("Unknown policy RPC method")
            connection.send({"value": pack(result)})
    except EOFError:
        return 0
    except BaseException:
        details = traceback.format_exc()
        print(details, flush=True)
        try:
            connection.send({"error": details})
        except (BrokenPipeError, OSError):
            pass
        return 1
    finally:
        try:
            _clear_probes()
        except Exception:
            pass
        if policy is not None and hasattr(policy, "close"):
            policy.close()
        connection.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--fd", type=int, required=True)
    parser.add_argument("--parent", type=int, required=True)
    args = parser.parse_args()
    raise SystemExit(worker(args.fd, args.parent))
