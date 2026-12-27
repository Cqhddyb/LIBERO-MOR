# Codex 098 · Real LIBERO frames through RUA `api.read`

Scope frozen before capture: `libero_spatial-01-i16-clean` from 096 (first
eligible Spatial task), same BDDL, task/init and ten settling ticks. Capture
only the initial 256×256 external and wrist RGB, with no policy call, action
rollout, label or model score. Require the settled-state digest to match. Log
whether each camera matches 096; do not re-render repeatedly to find a match.
No claims about the private RoboRSIBench backend. Aim: use a real sensor
payload to test our process boundary (atomic keys, immutable ref, decoded and
encoded views; identical source across clean and central RGB masking). A
synthetic child checks delivery. No real agent or SAM/GraspNet service.
## Observation and fix

The single H20 capture had the same initial MuJoCo digest and **both** camera
array hashes as the eligible 096 record. This matters: matching physics alone
was insufficient across the other pilot's Spatial task 0 worker restarts.

Real RGB exposed two defects that small dictionary tests missed. Observation
reference creation tried to serialize a NumPy array as JSON. Also, although
our protocol said 8 MiB, the loopback stream reader still imposed its smaller
default. With this source, even two PNGs in a base64 JSON message exceeded
that limit. The host now binds dtype, shape and sensor content, and keeps one
snapshot per current capture, not a growing history. A pinned subset read
cannot refresh pixels, add fields or use a stale frame after advancing. Both
stream endpoints apply the same 8 MiB cap, and the dispatcher exposes only
worker methods. A child process is not a security sandbox. Use trusted code.

[Verified frame report](frame_check.json): the worker received the same HWC
bytes by lossless PNG and by `uint8` RGB array transport, under both conditions.
One host fetch per condition. The two clean views were unchanged. After masking,
exactly 16,384 pixels changed per camera, and the independently constructed
expected images matched byte-for-byte. Mutating a child copy did not affect a
pinned reread. A batch including an unauthorized state channel returned no data.
`source_array_sha256` includes dtype and shape per 096; `worker_rgb_sha256` is
on C-order pixel bytes alone. Trial count for any real RUA remains zero here.

## Recheck

On the 096 simulation stack with an available EGL device, the same assets and
repo root + simulator dependencies on PYTHONPATH:

```bash
D=experiments/shared/codex-098-rua-native-frame-ipc
S=experiments/shared/codex-096-pi05-fixed-horizon-paired
MUJOCO_GL=egl __GL_THREADED_OPTIMIZATIONS=0 python "$D/capture.py" \
  --trace "$S/evidence/traces/libero_spatial/libero_spatial-01-i16-clean.json.gz" \
  --output /path/to/fresh.npz
python "$D/frame_ipc.py" /path/to/fresh.npz
python -m unittest discover -s "$D" -p 'test_*.py'
```

The second and third commands need only Python, NumPy and Pillow. The third
uses random RGB of the same size, not a second physical capture. No raw RGB or
host paths in Git. A different renderer may yield different hashes; do not
regenerate until success. The local IPC format (`view/front/rgb`,
`view/wrist/rgb`, `encoded` returning an `items` dictionary indexing separate PNG/NPY
attachments per the [read API](https://scalelab-evolve.github.io/docs/zh/docs/roborsibench/api-read/))
is our own transport, **not** evidence that the official plugin's key names,
encoding, stored-frame lifetime, permissions or wire protocol are identical.

A subsequent local recheck timed out before the worker connected. The client
now passes the URL-safe token as a single option even when it starts with a
hyphen (covered by a deterministic regression), drains output while the child
runs, and reports early exits rather than waiting for a missing connection.
The original transient failure had no captured child diagnostics, so its exact
cause is unconfirmed. Rechecking the same saved frame passed; no re-render.
