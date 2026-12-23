"""Native GR00T-N1.7 adapter for the official LIBERO checkpoints."""

from __future__ import annotations

import functools
import os
import sys
from pathlib import Path
from typing import Any, Mapping

import numpy as np

from ..vla_adapters import VLAAdapter, VLAObservation, _image_from_observation, _libero_state
from .base import ExternalModelPolicy, ModelDependencyError


_LIBERO_SUITES = ("libero_10", "libero_goal", "libero_object", "libero_spatial")
_ACTION_KEYS = ("x", "y", "z", "roll", "pitch", "yaw", "gripper")


class _GR00TClient:
    """Small official-protocol client without importing GR00T's model package."""

    def __init__(self, host: str, port: int, timeout_ms: int = 120_000) -> None:
        vendor = Path(__file__).resolve().parents[4] / ".vendor" / "groot_client"
        if vendor.is_dir() and str(vendor) not in sys.path:
            sys.path.insert(0, str(vendor))
        try:
            import msgpack
            import msgpack_numpy
            import zmq
        except ImportError as exc:
            raise ModelDependencyError(
                "GR00T-N1.7",
                "server mode needs msgpack, msgpack-numpy, and pyzmq in "
                f"{vendor}: {exc}",
                code="missing_dependency",
            ) from exc
        self._msgpack = msgpack
        self._msgpack_numpy = msgpack_numpy
        self._zmq = zmq
        self._host = str(host)
        self._port = int(port)
        self._timeout_ms = int(timeout_ms)
        self._context = self._zmq.Context()
        self._socket = None
        self._init_socket()

    def _init_socket(self) -> None:
        if self._socket is not None:
            self._socket.close(linger=0)
        self._socket = self._context.socket(self._zmq.REQ)
        self._socket.setsockopt(self._zmq.RCVTIMEO, self._timeout_ms)
        self._socket.setsockopt(self._zmq.SNDTIMEO, self._timeout_ms)
        self._socket.setsockopt(self._zmq.LINGER, 0)
        self._socket.connect(f"tcp://{self._host}:{self._port}")

    def _call(self, endpoint: str, data: dict[str, Any] | None = None) -> Any:
        request: dict[str, Any] = {"endpoint": endpoint}
        if data is not None:
            request["data"] = data
        try:
            payload = self._msgpack.packb(
                request,
                default=functools.partial(self._msgpack_numpy.encode, chain=lambda value: value),
            )
            self._socket.send(payload)
            response = self._msgpack.unpackb(
                self._socket.recv(),
                object_hook=functools.partial(
                    self._msgpack_numpy.decode, chain=lambda value: value
                ),
                raw=False,
            )
        except self._zmq.error.Again as exc:
            # A timed-out REQ socket cannot send its next request until a
            # response arrives. Recreate it so one failed episode does not
            # poison all subsequent evaluations.
            self._init_socket()
            raise TimeoutError(f"GR00T server timed out during {endpoint}") from exc
        if isinstance(response, Mapping) and "error" in response:
            raise RuntimeError(f"GR00T server error: {response['error']}")
        return response

    def ping(self) -> None:
        response = self._call("ping")
        if not isinstance(response, Mapping) or response.get("status") != "ok":
            raise RuntimeError(f"unexpected GR00T ping response: {response!r}")

    def reset(self, seed: int | None = None) -> None:
        options = None if seed is None else {"benchmark_seed": int(seed)}
        response = self._call("reset", {"options": options})
        if seed is not None and (
            not isinstance(response, Mapping) or response.get("benchmark_seed") != seed
        ):
            raise RuntimeError("GR00T server did not acknowledge the paired policy seed")

    def get_action(self, observation: dict[str, Any]) -> tuple[Any, Any]:
        response = self._call(
            "get_action", {"observation": observation, "options": None}
        )
        if not isinstance(response, (list, tuple)) or len(response) != 2:
            raise ValueError(f"malformed GR00T server response: {type(response).__name__}")
        return response[0], response[1]

    def close(self) -> None:
        self._socket.close(linger=0)
        self._context.term()


def _resolve_suite_checkpoint(checkpoint: str, suite: str | None) -> Path:
    """Resolve either a suite checkpoint or the four-suite checkpoint root."""

    root = Path(checkpoint).expanduser()
    if (root / "config.json").is_file():
        return root
    if suite not in _LIBERO_SUITES:
        raise ModelDependencyError(
            "GR00T-N1.7",
            f"checkpoint root requires suite in {_LIBERO_SUITES}, got {suite!r}",
            code="checkpoint_error",
        )
    selected = root / str(suite)
    if not (selected / "config.json").is_file():
        raise ModelDependencyError(
            "GR00T-N1.7",
            f"suite checkpoint is missing config.json: {selected}",
            code="checkpoint_error",
        )
    return selected


def _component(action: Mapping[str, Any], key: str) -> np.ndarray:
    """Return one GR00T action component as a horizon-length vector."""

    value = action.get(key)
    if value is None:
        value = action.get(f"action.{key}")
    if value is None:
        raise ValueError(f"GR00T action is missing {key!r}")
    array = np.asarray(value, dtype=np.float32)
    if array.ndim != 3 or array.shape[0] != 1 or array.shape[2] != 1:
        raise ValueError(
            f"GR00T action component {key!r} must have shape (1, T, 1), got {array.shape}"
        )
    return array[0, :, 0]


def _groot_action_chunk(action: Mapping[str, Any]) -> np.ndarray:
    """Convert GR00T's dictionary action chunk to normalized LIBERO actions."""

    columns = [_component(action, key) for key in _ACTION_KEYS]
    horizons = {column.shape[0] for column in columns}
    if len(horizons) != 1:
        raise ValueError(f"GR00T action components have inconsistent horizons: {sorted(horizons)}")
    chunk = np.stack(columns, axis=-1).astype(np.float32, copy=False)
    if not np.all(np.isfinite(chunk)):
        raise ValueError("GR00T returned non-finite action values")

    # The LIBERO training data stores gripper as 0=close, 1=open. The
    # robosuite controller expects +1=close, -1=open. This is the exact
    # normalize -> binarize -> invert sequence in GR00T's official evaluator.
    chunk[:, -1] = -np.sign(2.0 * chunk[:, -1] - 1.0)
    return np.clip(chunk, -1.0, 1.0)


class _GR00TBackend(VLAAdapter):
    """In-process wrapper around the official ``Gr00tPolicy`` implementation."""

    def __init__(
        self,
        checkpoint: str,
        *,
        repo_path: str | None = None,
        suite: str | None = None,
        device: str | None = None,
        num_open_loop_steps: int = 8,
        strict: bool = True,
        server_host: str | None = None,
        server_port: int = 5555,
        server_timeout_ms: int = 120_000,
        **_: Any,
    ) -> None:
        self.checkpoint = _resolve_suite_checkpoint(checkpoint, suite)
        self.device = str(device or "cuda:0")
        self.num_open_loop_steps = max(1, int(num_open_loop_steps))
        self._actions: list[np.ndarray] = []
        self._client: _GR00TClient | None = None
        self._seed: int | None = None
        if server_host:
            self._client = _GR00TClient(
                str(server_host), int(server_port), timeout_ms=int(server_timeout_ms)
            )
            self._client.ping()
            self.policy = self._client
            return

        root = str(
            Path(
                repo_path
                or os.getenv("GROOT_ROOT")
                or str(Path(__file__).resolve().parents[4] / "third_party/Isaac-GR00T")
            ).expanduser()
        )
        if not os.path.isdir(root):
            raise ModelDependencyError(
                "GR00T-N1.7", f"source root not found: {root}", code="missing_dependency"
            )
        if root not in sys.path:
            sys.path.insert(0, root)
        try:
            from gr00t.policy.gr00t_policy import Gr00tPolicy
        except Exception as exc:
            raise ModelDependencyError(
                "GR00T-N1.7",
                f"GR00T dependency import failed: {exc}",
                code="missing_dependency",
            ) from exc

        if device is None:
            try:
                import torch

                device = "cuda:0" if torch.cuda.is_available() else "cpu"
            except ImportError:
                device = "cpu"
        self.device = str(device)
        try:
            import gr00t.model.gr00t_n1d7.processing_gr00t_n1d7 as _groot_proc
            from transformers import AutoConfig, Qwen3VLForConditionalGeneration

            _orig_bp = _groot_proc.build_processor

            def _offline_qwen3vl_processor(model_name: str, loading_kwargs: dict) -> Any:
                if model_name == "nvidia/Cosmos-Reason2-2B" and not os.environ.get("HF_TOKEN"):
                    model_name = "Qwen/Qwen3-VL-2B-Instruct"
                return _orig_bp(model_name, loading_kwargs)

            _orig_qwen_fp = Qwen3VLForConditionalGeneration.from_pretrained

            def _local_arch_qwen3vl(model_name: str, *args: Any, **kwargs: Any) -> Any:
                if model_name == "nvidia/Cosmos-Reason2-2B" and not os.environ.get("HF_TOKEN"):
                    cfg = AutoConfig.from_pretrained("Qwen/Qwen3-VL-2B-Instruct")
                    if kwargs.get("attn_implementation"):
                        cfg._attn_implementation = kwargs["attn_implementation"]
                    inst = Qwen3VLForConditionalGeneration(cfg)
                    if kwargs.get("torch_dtype") is not None:
                        inst = inst.to(dtype=kwargs["torch_dtype"])
                    return inst
                return _orig_qwen_fp(model_name, *args, **kwargs)

            _groot_proc.build_processor = _offline_qwen3vl_processor
            Qwen3VLForConditionalGeneration.from_pretrained = _local_arch_qwen3vl  # type: ignore[assignment]
            try:
                self.policy = Gr00tPolicy(
                    embodiment_tag="LIBERO_PANDA",
                    model_path=str(self.checkpoint),
                    device=self.device,
                    strict=bool(strict),
                )
            finally:
                _groot_proc.build_processor = _orig_bp
                Qwen3VLForConditionalGeneration.from_pretrained = _orig_qwen_fp  # type: ignore[assignment]
        except Exception as exc:
            raise ModelDependencyError(
                "GR00T-N1.7",
                f"checkpoint loading failed for {self.checkpoint}: {exc}",
                code="checkpoint_error",
            ) from exc

    @staticmethod
    def _model_observation(observation: VLAObservation) -> dict[str, Any]:
        state = _libero_state(observation)
        if state.shape != (8,):
            raise ValueError(f"GR00T LIBERO state must have shape (8,), got {state.shape}")
        return {
            "video": {
                "image": _image_from_observation(observation)[None, None],
                "wrist_image": _image_from_observation(observation, wrist=True)[None, None],
            },
            "state": {
                "x": state[0:1][None, None],
                "y": state[1:2][None, None],
                "z": state[2:3][None, None],
                "roll": state[3:4][None, None],
                "pitch": state[4:5][None, None],
                "yaw": state[5:6][None, None],
                "gripper": state[6:8][None, None],
            },
            "language": {
                "annotation.human.action.task_description": [[str(observation.language)]]
            },
        }

    def set_seed(self, seed: int) -> None:
        self._seed = int(seed)

    def reset(self) -> None:
        self._actions.clear()
        if self._client is not None and self._seed is not None:
            self._client.reset(seed=self._seed)
        else:
            self.policy.reset()
            if self._seed is not None:
                import random
                import torch

                random.seed(self._seed)
                np.random.seed(self._seed)
                torch.manual_seed(self._seed)
                if torch.cuda.is_available():
                    torch.cuda.manual_seed_all(self._seed)

    def predict(self, observation: VLAObservation) -> np.ndarray:
        if not self._actions:
            try:
                output = self.policy.get_action(self._model_observation(observation))
            except Exception as exc:
                raise RuntimeError(f"GR00T get_action failed: {exc}") from exc
            action = output[0] if isinstance(output, tuple) else output
            if not isinstance(action, Mapping):
                raise ValueError(f"GR00T returned {type(action).__name__}, expected action mapping")
            chunk = _groot_action_chunk(action)
            steps = min(self.num_open_loop_steps, len(chunk))
            self._actions.extend(np.ascontiguousarray(row) for row in chunk[:steps])
        if not self._actions:
            raise ValueError("GR00T returned an empty action chunk")
        return self._actions.pop(0)

    def close(self) -> None:
        self._actions.clear()
        if self._client is not None:
            self._client.close()
            self._client = None
        self.policy = None


class GR00TN1Policy(ExternalModelPolicy):
    model_id = "groot_n1"
    model_type = "groot"
    family = "robot_foundation_model"
    default_frequency_hz = 20
    image_shape = "HWC RGB (official GR00T LIBERO preprocessing)"

    def __init__(self, **kwargs: Any):
        super().__init__(**kwargs)
        self.name = self.policy_name or "GR00T-N1.7"

    def _build_backend(self) -> VLAAdapter:
        if self.adapter_target:
            return self._build_external_backend()
        if self.checkpoint is None:
            raise ModelDependencyError(self.name, "checkpoint is required", code="missing_checkpoint")
        return _GR00TBackend(self.checkpoint, **self.adapter_kwargs)

    def set_seed(self, seed: int) -> None:
        backend = self.load_checkpoint()
        setter = getattr(backend, "set_seed", None)
        if callable(setter):
            setter(seed)


# Keep the spelling ergonomic for downstream code that writes ``GrootPolicy``.
GrootPolicy = GR00TN1Policy

__all__ = ["GR00TN1Policy", "GrootPolicy"]
