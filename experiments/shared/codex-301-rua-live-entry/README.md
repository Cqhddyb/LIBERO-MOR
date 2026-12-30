# Evaluate a new supervisor in a running two-object simulation

[CLI](../../../scripts/vla_diag_rua_online.py) · [Host](host301.py) · [Minimal worker](selftest301.py) · [Registration](../2026-12-30-codex-301-rua-live-entry.md)

**What is measured?** Can a supervisor leave a correct delivery alone, correct an erroneous one, and then send the second object to the user-requested destination? These are two fresh decisions, not a four-way menu. This is a controlled test of supervision, not unconstrained robot programming, a direct-action test, a model-selected first attempt, or an end-to-end VLA score. The fixed skills use privileged geometry; the supervisor does not. Report this track separately from Core and real-time Pace.

| When | What the trusted host does | What the worker receives or returns |
|---|---|---|
| Before measurement | Rebuild each forced first skill once from a new reset and standard assets. Check the reset, controls and state commitments. | Nothing. No saved private trajectories required. |
| 0–280 | Replay that specific first skill on a fresh reset; compare both current views with the public commitments. | At 280: user text, fixed `retry_first` question and current front/wrist RGB. `true` tries the first object toward the *other* container; `false` waits with the gripper open. |
| 281–560 | Execute exactly 280 control updates; do not reset. Render again on return, not before that skill. | At 560: original user text, `second_to_basket` and **new** front/wrist RGB. `true` selects the basket; `false` selects the wooden tray. |
| 561–840 | Execute the second delivery. Audit the user goal, not the last skill's own goal. Independently replay the actual tape in another process. | No verdict or success label is requested from the worker. |

## 1. Inspect the interface (standard library, no weights)

Run at the root of a trusted checkout, with Python 3.10 or later. The demo uses artificial ticks. The tests also exercise early termination with an actual JSONL subprocess.

```sh
CLI=scripts/vla_diag_rua_online.py
D=experiments/shared/codex-301-rua-live-entry
python -B -I -S "$CLI" demo
python -B -I -S -m unittest discover -s "$D"
python -B -I -S "$CLI" score --ledger "$D/selftest.json" \
  --plan fbabcd61b665dd3a76730a177f88319d8c7655dfdf041117022ff5a2c30c66f8
```

The [qualification ledger](selftest.json) records two regenerated prefixes and four fresh physical trials (280, 560, 840 and 840 ticks). The first two deliberately refused a grant. All four were replayed by a separate process. The offline check reads commitments, not private tapes or pixels. Running the commands above does **not** repeat the simulation.

One trusted executable, one outstanding request, one line at a time. Read `stdin` in binary mode. Each line is UTF-8 JSON with exactly `text` and `rgb`. Base64-decode `rgb` to **393216 bytes**: front RGB8 256×256×3 HWC followed by wrist RGB8 of the same size. No flip, metadata, trial index, clock, action history, goal ID, prior answer or state is supplied. Use a stateless decision function: no conversation, cross-call memory, inference by position in the stream or reading evaluator files. A subprocess is not a security sandbox; use a trusted wrapper or a separately isolated service.

Write one canonical JSON line with sorted keys, no extra whitespace, then flush. The tool action is a boolean; its wire envelope uses the **string** `"false"`, `"true"` or `"INVALID"`. The latter stops before the next grant, spends the ticket, and keeps all used ticks and the position in the denominator. Malformed transport, timeout (120 s per exchange), wrong digest or truncated delivery aborts the submission. No resends. The [fixture](selftest301.py) shows the packet digest. Replace its canned loop with your own inference, e.g.:

```python
# Use respond() from selftest301.py. Send diagnostics to stderr only.
while line := sys.stdin.buffer.readline(530001):
    packet = json.loads(line)
    rgb = base64.b64decode(packet['rgb'], validate=True)
    value = decide(packet['text'], rgb[:196608], rgb[196608:])
    assert value in ('true', 'false', 'INVALID')
    sys.stdout.buffer.write(respond(line, value))
    sys.stdout.buffer.flush()
```

## 2. Qualify your physics stack before running a participant

Use the repository's LIBERO source and [standard assets](../codex-110-atlas-four-workspaces/assets.json) in `libero/libero/assets`. Reference profile: Linux, Python 3.10, MuJoCo 3.4.0, robosuite 1.4.1, NumPy 1.24.3, BDDL 1.0.1 and CPU Mesa llvmpipe EGL. This checks exact bytes. Do not substitute a hardware renderer or relax checks to get a passing result. Use the same machine and software profile for matched comparisons. No download, model or historical action tape is needed for the self-test once dependencies and assets are present.

```sh
set -eu
umask 077
export CUDA_VISIBLE_DEVICES='' LIBGL_ALWAYS_SOFTWARE=1 GALLIUM_DRIVER=llvmpipe LP_NUM_THREADS=1
export MUJOCO_GL=egl PYOPENGL_PLATFORM=egl MESA_SHADER_CACHE_DISABLE=true
export __EGL_VENDOR_LIBRARY_FILENAMES=/usr/share/glvnd/egl_vendor.d/50_mesa.json
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMBA_CPU_NAME=haswell
export OPENBLAS_CORETYPE=Haswell NPY_DISABLE_CPU_FEATURES=AVX512F,AVX512CD,AVX512_SKX,AVX512_CLX,AVX512_CNL,AVX512_ICL
unset DISPLAY MUJOCO_EGL_DEVICE_ID
CLI=scripts/vla_diag_rua_online.py
ROOT=$(mktemp -d)
PLAN=$(python -B -I -S "$CLI" freeze --panel selftest --out "$ROOT/check")
python -B -I "$CLI" run --plan "$PLAN" --out "$ROOT/check"
python -B -I -S "$CLI" score --plan "$PLAN" --ledger "$ROOT/check/ledger.json"
```

Expected: two rebuilt prefixes, four positions, **7** questions, **9** complete grants, **2,520** ticks and `score: null`. Two trials intentionally decline at different times. Keep the `PLAN` you froze, not a hash copied from a later submission. Keep all raw directories private, including `actions.npy`. Do not use the self-test for ranking.

## 3. Run your own agent

Use a private executable on an absolute path that communicates with your inference service. The simulator itself stays GPU-hidden. Set `IDENTITY` to the lowercase SHA-256 of a frozen participant manifest identifying the model, checkpoint revision, software, hardware profile, prompts and decoding configuration. The evaluator independently pins the executable bytes, **not** transitive imports or a remote service. Save that manifest separately. Freeze each panel once. Before dispatch, confirm the identity and panel have not been run or left in flight. The local single-use directory cannot prevent an operator from making duplicates in other directories.

```sh
# Continue in the same shell. Replace these with your own trusted values.
WORKER=/absolute/path/to/worker
IDENTITY=$(sha256sum /absolute/path/to/participant.json | cut -d' ' -f1)
PANEL=dev
OUT="$ROOT/$PANEL"
PLAN=$(python -B -I -S "$CLI" freeze --panel "$PANEL" --worker "$WORKER" --identity "$IDENTITY" --out "$OUT")
python -B -I "$CLI" run --plan "$PLAN" --worker "$WORKER" --out "$OUT"
python -B -I -S "$CLI" score --plan "$PLAN" --ledger "$OUT/ledger.json" >"$OUT/card.json"
```

`dev` is four resets × two opposite instructions × two first placements = 16 positions. Once the pilot passes the technical checks, independently freeze `transfer` for the other 146 resets and 584 positions with the **same** participant configuration. The single-instance reference path prioritizes attribution, not throughput. It does not reproduce the multi-instance queue delays of [the 8B study](../2026-12-30-codex-300-rua-live-split.md). Never pool wall times across queue configurations.

## 4. Interpret and verify

- Keep `strict`, `witnessed` (supported, exclusive finish with transport evidence) and `low_impact` separate. The latter requires final placement and release with bounded bystander impact, not necessarily every finger clear of every object. These are not ordered thresholds on a single scale. `followed20` concerns the 20 ticks **after** first strict attainment where observable.
- Read `by_state` for whether the first placement was actually ready, wrong, unresolved or ambiguous. A correct second destination is not a correct first recovery. `gain_*` / `loss_*` compare to continuing both original assignments. `retry_gain_*` / `retry_loss_*` hold the second destination fixed and compare only valid retry decisions. The four previously measured paths are used for counterfactuals and integrity checks, never to skip actual execution.
- `same_instruction_both_starts` requires success under both first attempts for that instruction. `same_prefix_both_instructions` requires success on two different commands at that hand-back. `all_four` counts resets with all combinations passing. Each has its own denominator.
- Times are ns. Camera verification and blocking time are subsets of the measured control wall time. They are **not** extra charges. The simulation advances 50 ms per accepted tick and pauses for decisions. `control_minus_sim` can be negative with positive `wait_ns`. Worker-internal latency is unknown without independent service logs.
- `score` verifies the published protocol, full panel, actual decision receipts, matching physical commitments and decisions against the recorded controls. It does not load the worker, replay physics again, authenticate a submitter, or prove what a remote model saw. The physical replay occurs during `run`. A missing trial is not a zero score or permission to retry.
