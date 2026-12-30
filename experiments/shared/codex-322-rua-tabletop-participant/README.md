# Evaluate a supervisor on four tables

[Protocol and reader](../../../scripts/vla_diag_rua_tabletop_participant.py) · [Host](host322.py) · [Registration](../2026-12-31-codex-322-rua-tabletop-participant.md) · [Scripted qualification](../codex-321-rua-tabletop-live/README.md) · [Physical controls](../codex-319-rua-tabletop-controls/README.md)

**Scope:** 4 resets × 2 first deliveries × 2 opposed user goals = 16 scored positions. One object pair, not 16 independent tasks. This is a supervised choice between fixed skills, not an unrestricted code agent or native direct control. Never pool this pilot with the earlier 584-position panel. No participant result is produced by the unit tests.

**中文接入**：准备只读文字和双相机 RGB 的可信 JSONL 工作端。先冻结模型身份、启动器和清单，再按原样执行，最后用独立保存的摘要和物理对照离线复算。第一个交还点拆问“当前在哪”和“用户要去哪”；第二个交还点的去向仍由模型选择。首次或第二次拒答留在分母，只分别记 280 或 560 个实际步。动作选对也可能是两个判断同时错，故分别计数。

## Worker contract

Use the [serial composed/direct contract](../codex-316-rua-composed-live/README.md). The host already runs the adapter; supply the **inner peer**, not another copy of the adapter. It receives one canonical JSON line containing only `text` and `rgb` (base64 of front then wrist, each 256 × 256 RGB8 in row-major order). At tick 280 it asks about current and requested bins separately, using the same fresh publication. It retries A only on disagreement. At tick 560 it sends the next observation with the second destination question, unchanged. `true` means basket, `false` means tray. Reply with the canonical question digest and `true`, `false` or `INVALID` **as strings**. For example, in a trusted worker that has implemented `predict`:

```python
import base64, hashlib, json, sys
for line in sys.stdin.buffer:
    msg = json.loads(line)
    rgb = base64.b64decode(msg['rgb'], validate=True)
    cut = 256 * 256 * 3
    assert len(rgb) == 2 * cut
    parts = (msg['text'].encode(), rgb[:cut], rgb[cut:])
    key = hashlib.sha256(b''.join(hashlib.sha256(p).digest() for p in parts)).hexdigest()
    answer = predict(msg['text'], rgb[:cut], rgb[cut:])
    assert answer in ('true', 'false', 'INVALID')
    print(json.dumps({'answer': answer, 'question': key}, sort_keys=True, separators=(',', ':')), flush=True)
```

A tie is a real abstention. A malformed or late response is an invalid run, not an abstention. There is no hello. One persistent process, one request at a time, no sharing answers across sessions, no unrequested output on stdout. Use stateless inference. Each inner exchange has a 50 s guard and the outer decision has a 120 s guard. These are integrity limits, **not** deployment deadlines.

## Freeze, execute, score

From the checkout root, Python 3.10+ suffices for the reader and tests. The host needs the exact [physics stack, standard assets and environment exports](../codex-301-rua-live-entry/README.md#2-qualify-your-physics-stack-before-running-a-participant). Use a trusted executable or isolated relay. Subprocess separation is not a sandbox: the organizer must restrict the peer's filesystem, network, devices and environment. Do not provide the evaluator, reference records, actions or original images to the peer. Keep the host and replay on software rendering. The host rebuilds the eight 280-step prefixes; no private action tapes are required.

```sh
set -eu
umask 077
CLI=scripts/vla_diag_rua_tabletop_participant.py
python -B -I -S -m unittest discover -s experiments/shared/codex-322-rua-tabletop-participant
# Set PEER to the absolute executable path. ID is the SHA-256 of the participant
# manifest (weights, runtime, preprocessing, decoding and all launcher dependencies).
OUT="$(mktemp -d)/trial"
PLAN=$(python -B -I -S "$CLI" freeze --participant "$ID" --peer "$PEER" --out "$OUT")
printf 'Register before running: %s\n' "$PLAN"
python -B -I "$CLI" run --peer "$PEER" --out "$OUT" --plan "$PLAN"
# Set SEAL to the independently recorded final digest printed after SEALED.
python -B -I -S "$CLI" score --ledger "$OUT/ledger.json" --plan "$PLAN" --seal "$SEAL"
```

Save the plan and receipt digests outside the run directory. Preserve spent directories even on failure; never replace a position. The local lock does not prevent someone creating a new directory. The `score` command accepts canonical JSON with a trailing LF, optionally gzipped. A generic result attests only to a **declared** participant and the trusted host's records. The [dedicated 8B enrollment](../codex-320-rua-composed-peer/README.md) additionally requires `--worker` with canonical `{"calls":[...],"gate":{...}}` and `--worker-seal` (SHA-256 of the canonical object without the trailing LF). Freeze the original worker receipts independently. Do not label an unknown backend as the dedicated model.

## Read the card

- `score.total.n` stays 16. `strict` tests final joint contact-free completion; `low_impact` is a separate minimal-effect criterion; `witnessed` also requires transport and exclusive support. `gain_*` and `loss_*` compare against the original plan. `retry_gain_*` and `retry_loss_*` hold B at the **chosen** destination for completed retries.
- `switches` instead fixes B at the **requested** destination. `physical.must_switch` counts pairs in which only waiting on the correct start and retrying on the wrong start can pass. Report both decisions and the actual finish, not a score that assumes a correct B. Fixed-goal and fixed-observation pairs reuse the same positions. A missing feasible path only concerns this skill library and budget.
- `first` separates current location, requested location and cancellation of two wrong answers. `grants` records hand-backs, early stops and unissued blocks. The camera retains its renderer but not old observations. `timing` uses nanoseconds. The worker's synchronized service interval, when available, is **inside** inner exchange time, which is inside host blocking time. Do not add them. These are measured lockstep times, not a 20 Hz real-time success claim.
- The offline reader checks commitments, matched control paths, delivery chronology, costs and verdicts. The independent simulation runs at execution time; digests alone cannot recreate private observations or prove the worker had no hidden side channel.

## Optional pre-warmed local transport

[relay322.py](relay322.py) connects one trusted Linux host to an already started peer. Put a single executable copy in a new organizer-only directory (0700) and freeze that copy as `--peer`. From that directory the organizer starts the isolated model with buffered stdin/stdout pipes, waits for its **independently verified** communication gate, creates `listener()` and calls `serve(socket, process)` alongside host execution. Only one connection is accepted. The relay carries the exact same JSONL in each direction, does not select answers or cache duplicates, and rejects a trailing response or nonzero model exit. Use an outer job deadline as well as the per-exchange guard. Account for the worker startup, prefix generation, active execution and independent replay separately. Do not compare warm and cold participants as a throughput experiment.
