#!/usr/bin/env python3
"""Launch a LIBERO command with a headless MuJoCo rendering backend.

The launcher is intentionally a small process wrapper: ``MUJOCO_GL`` and
``PYOPENGL_PLATFORM`` must be set *before* importing robosuite / MuJoCo.  It
also runs a tiny render preflight, which turns opaque EGL errors into an
actionable message before a long benchmark starts.

Examples::

    python scripts/run_headless.py --backend auto --gpu 0 -- \
      scripts/evaluate_multimodal_benchmark.py --model random \
      --manifest manifests/libero_10_libero_original_seed2026.json \
      --max-episodes 1 --output /tmp/smoke.jsonl

    python scripts/run_headless.py --backend auto --gpu 0 -- \
      scripts/run_multimodal_model_matrix.py --matrix models.json \
      --manifest manifests/libero_10_libero_original_seed2026.json

``auto`` prefers accelerated EGL.  If EGL cannot create a context and an
``Xvfb`` binary is available, it starts a temporary virtual X display and
uses GLFW.  OSMesa can be selected explicitly for software rendering.
"""

from __future__ import annotations

import argparse
import os
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path


_PREFLIGHT = (
    "import mujoco; "
    "m=mujoco.MjModel.from_xml_string("
    "'<mujoco><worldbody><light pos=\\\"0 0 3\\\"/>'"
    "'<geom type=\\\"box\\\" size=\\\".2 .2 .2\\\"/>'"
    "'<camera name=\\\"cam\\\" pos=\\\"1 0 1\\\" "
    "xyaxes=\\\"0 1 0 -0.7 0 0.7\\\"/></worldbody></mujoco>'"
    "); d=mujoco.MjData(m); r=mujoco.Renderer(m,8,8); "
    "r.update_scene(d,camera='cam'); r.render(); "
    "getattr(r,'close',lambda:None)(); print('HEADLESS_RENDER_PASS')"
)


def _command(args: list[str], python: str) -> list[str]:
    """Resolve a Python script shorthand into an executable command."""
    if not args:
        raise ValueError("missing command; put it after '--'")
    if args[0] in {"--", "-"}:
        args = args[1:]
    if not args:
        raise ValueError("missing command; put it after '--'")
    first = Path(args[0])
    if first.suffix == ".py" or args[0].startswith(("scripts/", "./scripts/")):
        return [python, *args]
    return args


def _python_for_command(cmd: list[str], fallback: str) -> str:
    """Return the interpreter used by a command for the render preflight."""
    name = Path(cmd[0]).name.lower()
    if "python" in name:
        return cmd[0]
    return fallback


def _with_jax_preload(cmd: list[str], fallback: str) -> list[str]:
    """Initialize JAX before a Python entrypoint imports another CUDA stack."""

    python = _python_for_command(cmd, fallback)
    if not cmd or Path(cmd[0]).name.lower().find("python") < 0:
        raise ValueError("--preload-jax requires a Python command")
    if len(cmd) < 2 or not cmd[1].endswith(".py"):
        raise ValueError("--preload-jax requires a Python script entrypoint")
    bootstrap = (
        "import runpy,sys,jax; "
        "print('preloaded JAX devices:',jax.devices(),flush=True); "
        "script=sys.argv[1]; sys.argv=sys.argv[1:]; "
        "runpy.run_path(script,run_name='__main__')"
    )
    return [python, "-c", bootstrap, *cmd[1:]]


def _base_env(backend: str, gpu: int | None) -> dict[str, str]:
    env = dict(os.environ)
    # robosuite imports Numba in a way that attempts to locate cache files in
    # some external environments.  This is harmless to disable for evaluation
    # and avoids an unrelated startup failure.
    env["NUMBA_DISABLE_JIT"] = "1"
    if backend == "egl":
        env["MUJOCO_GL"] = "egl"
        env["PYOPENGL_PLATFORM"] = "egl"
        if gpu is not None:
            env["MUJOCO_EGL_DEVICE_ID"] = str(gpu)
        elif env.get("MUJOCO_EGL_DEVICE_ID") and not env["MUJOCO_EGL_DEVICE_ID"].isdigit():
            # MuJoCo accepts -1 as a constructor argument, but the environment
            # variable itself must be a non-negative integer.
            env.pop("MUJOCO_EGL_DEVICE_ID", None)
    elif backend == "osmesa":
        env["MUJOCO_GL"] = "osmesa"
        env["PYOPENGL_PLATFORM"] = "osmesa"
        env.pop("MUJOCO_EGL_DEVICE_ID", None)
    elif backend == "glfw":
        env["MUJOCO_GL"] = "glfw"
        env.pop("PYOPENGL_PLATFORM", None)
        env.pop("MUJOCO_EGL_DEVICE_ID", None)
    else:
        raise ValueError(f"unsupported backend: {backend}")
    return env


def _preflight(python: str, env: dict[str, str]) -> tuple[bool, str]:
    try:
        proc = subprocess.run(
            [python, "-c", _PREFLIGHT],
            env=env,
            text=True,
            capture_output=True,
            timeout=30,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return False, f"{type(exc).__name__}: {exc}"
    output = "\n".join(x for x in (proc.stdout, proc.stderr) if x).strip()
    if proc.returncode == 0:
        return True, output
    return False, output or f"preflight exited with code {proc.returncode}"


def _start_xvfb() -> tuple[subprocess.Popen[bytes], str]:
    xvfb = shutil.which("Xvfb") or shutil.which("xvfb")
    if not xvfb:
        raise FileNotFoundError(
            "Xvfb is not installed. Install it with `sudo apt-get install xvfb` "
            "or use the EGL backend on a GPU-enabled host."
        )
    # Pick a display that is unlikely to collide, then verify it is usable via
    # the MuJoCo preflight.  The process is cleaned up in the finally block.
    for display_num in range(90, 110):
        display = f":{display_num}"
        proc = subprocess.Popen(
            [xvfb, display, "-screen", "0", "1280x1024x24", "-ac", "-nolisten", "tcp"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        time.sleep(0.15)
        if proc.poll() is None:
            return proc, display
        proc.kill()
    raise RuntimeError("could not start Xvfb on displays :90 through :109")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--backend", choices=("auto", "egl", "osmesa", "xvfb"), default="auto")
    ap.add_argument(
        "--gpu", type=int, default=None,
        help="Physical EGL device index. Omit to let EGL choose the first visible GPU.",
    )
    ap.add_argument(
        "--python", default=sys.executable,
        help="Interpreter used when the command is a .py script (default: current Python)",
    )
    ap.add_argument(
        "--preload-jax", action="store_true",
        help="Initialize JAX before running a Python script (needed by mixed JAX/PyTorch CUDA runtimes)",
    )
    ap.add_argument("--no-preflight", action="store_true", help="Skip the tiny MuJoCo render check")
    ap.add_argument("command", nargs=argparse.REMAINDER, help="Command to execute after '--'")
    args = ap.parse_args()
    cmd = _command(args.command, args.python)
    if args.preload_jax:
        cmd = _with_jax_preload(cmd, args.python)
    preflight_python = _python_for_command(cmd, args.python)

    if args.gpu is not None and args.gpu < 0:
        ap.error("--gpu must be non-negative")

    root = Path(__file__).resolve().parents[1]
    env = dict(os.environ)
    env.setdefault("PYTHONPATH", str(root))
    xvfb_proc: subprocess.Popen[bytes] | None = None
    selected = "egl" if args.backend == "auto" else ("xvfb/glfw" if args.backend == "xvfb" else args.backend)

    try:
        if args.backend == "xvfb":
            xvfb_proc, display = _start_xvfb()
            env = _base_env("glfw", None)
            env["DISPLAY"] = display
        elif args.backend == "auto":
            env = _base_env("egl", args.gpu)
            ok, detail = (True, "skipped") if args.no_preflight else _preflight(preflight_python, env)
            if not ok:
                xvfb = shutil.which("Xvfb") or shutil.which("xvfb")
                if xvfb:
                    xvfb_proc, display = _start_xvfb()
                    selected = "xvfb/glfw"
                    env = _base_env("glfw", None)
                    env["DISPLAY"] = display
                    if not args.no_preflight:
                        ok2, detail2 = _preflight(preflight_python, env)
                        if not ok2:
                            raise RuntimeError(f"EGL preflight failed:\n{detail}\n\nXvfb/GLFW preflight failed:\n{detail2}")
                else:
                    raise RuntimeError(
                        "EGL preflight failed and Xvfb is unavailable.\n"
                        f"{detail}\n\n"
                        "On a GPU server, run outside a restricted container and expose NVIDIA "
                        "graphics devices; otherwise install Xvfb or OSMesa."
                    )
        else:
            env = _base_env(selected, args.gpu)
            if not args.no_preflight:
                ok, detail = _preflight(preflight_python, env)
                if not ok:
                    raise RuntimeError(f"{selected} preflight failed:\n{detail}")

        print(f"headless backend: {selected}; command: {' '.join(cmd)}", flush=True)
        return subprocess.run(cmd, env=env, cwd=str(root), check=False).returncode
    except KeyboardInterrupt:
        return 130
    finally:
        if xvfb_proc is not None and xvfb_proc.poll() is None:
            xvfb_proc.send_signal(signal.SIGTERM)
            try:
                xvfb_proc.wait(timeout=2)
            except subprocess.TimeoutExpired:
                xvfb_proc.kill()


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (FileNotFoundError, RuntimeError, ValueError) as exc:
        print(f"run_headless: {exc}", file=sys.stderr)
        raise SystemExit(2)
