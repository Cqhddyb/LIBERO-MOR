# Run a supervisor with a reset-scoped camera

[New entry point](../../../scripts/vla_diag_rua_fresh.py) · [Same worker protocol as the original host](../codex-301-rua-live-entry/README.md) · [Controlled cost study](../codex-303-rua-camera-cost/README.md) · [Registration](../2026-12-30-codex-305-rua-live-camera.md)

**Choose one host profile before comparing participants.** The original host recreates a renderer for each read. The opt-in profile `rua-live-fresh-pairs-v1` keeps one renderer from the first hand-back to the end of **one** reset. Each question still costs two real productions of both RGB views. No pixels are reused, not even within one hand-back. The second question uses the state reached by actually executing the first answer; its image hashes are not known in advance. The replay process continues to create a new renderer for each observation. It never contacts the worker.

**中文接入**：沿用[原有双交还协议](../codex-301-rua-live-entry/README.md)，只换宿主入口，不换工作端。先做下方离线复核，再在标准物理环境重新生成自检。正式评测按同一配置依次冻结开发 16 位置和迁移 584 位置。严禁只给某个模型更快的相机、用缓存冒充第二次取证、把裁判时间算成推理时间，或将旧版轨迹冒充新版执行。

## Read the qualification without running physics

From the repository root with Python 3.10+ (standard library only):

```sh
D=experiments/shared/codex-305-rua-live-camera
CLI=scripts/vla_diag_rua_fresh.py
python -B -I -S -m unittest discover -s "$D"
python -B -I -S "$D/parity305.py"
python -B -I -S "$CLI" score --ledger "$D/selftest.json" \
  --plan e6b331a51c0f01b678f74b1e5fe750450047185d0b876a51fa9a38a776728fa3
```

The [four recorded qualifications](selftest.json) used two regenerated prefixes, seven fixture replies, nine complete grants and 2,520 ticks. One stopped at 280, one at 560, two ran to 840. All four were independently replayed. The live host made **14** real front/wrist pairs with **4** contexts and **0** cache hits. [Cross-profile comparison](parity305.py) checks the exact questions, image packets, responses, executed action and state commitments, hand-back states, time in simulation and verdicts against the original host. Session identities, grants and chains must **not** match. The expected invariant digest is `b6a498fdc7b613627bc0ee16c7fea08b176b5401b93fb06953a750ec34816f5f`. This is a technical equivalence check, **not** a speed comparison or a model score.

## Run a new participant

Use the same assets, CPU software-rendering environment, process isolation, JSONL worker, horizons, identity manifest and panels as in [steps 2–3 of the host guide](../codex-301-rua-live-entry/README.md#2-qualify-your-physics-stack-before-running-a-participant). Set the environment exports in that guide first. Use the new `CLI` for **all three commands**. The fixture is a transport/physics test, not an agent. Preserve spent folders after every attempted run, including unsuccessful ones. The local directory is not a global reservation system.

```sh
set -eu
umask 077
CLI=scripts/vla_diag_rua_fresh.py
ROOT=$(mktemp -d)
OUT="$ROOT/qualification"
PLAN=$(python -B -I -S "$CLI" freeze --panel selftest --out "$OUT")
python -B -I "$CLI" run --plan "$PLAN" --out "$OUT"
python -B -I -S "$CLI" score --plan "$PLAN" --ledger "$OUT/ledger.json"
```

For your trusted executable, supply `--worker "$WORKER"` at freeze and run, and `--panel dev --identity "$IDENTITY"` instead of `--panel selftest` at freeze. Use a new directory. Only after qualification, approval and a duplicate check may you separately register `transfer` with the same participant. An agent must not carry state across inquiries or access evaluator files. The wire protocol alone cannot enforce this. Fixed skills have privileged geometry; the supervisor receives only the text and the ordered image pair. The controller has a **forced** first attempt, then a retry choice and a routing choice. This is not autonomous direct control, hidden-state-free low-level skills, a real-time score, or a test of free-form code generation.

## Audit the clocks

`primary_camera.productions` counts **pairs**, not single images. `camera_ns` is the read and verification portion of `control_wall`. `wait_ns` is actual host blocking, also inside `control_wall`; it is not pure inference or `control_minus_sim`. `renderer_close_ns` is outside control and judge time but included in `total_including_reset_judge`. `camera_including_close_ns` is a derived sum, not another charge. No worker-side instrumentation means `worker_per_call` is unknown, not zero. Prefix building and independent replay are separate from the participant's primary clock. Do not pool times across profiles, parallelism levels or hardware.
