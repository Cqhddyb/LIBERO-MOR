# Will your host stop when the supervisor abstains?

[Registration](../2026-12-31-codex-326-rua-return-smoke.md) · [Auditor](../../../scripts/vla_diag_rua_return_smoke.py) · [Standalone JSONL worker](stop326.py) · [Four-table entry](../codex-322-rua-tabletop-participant/README.md)

**中文自检**：接真实上层之前，先测两次交还点能否合法拒答。工作端只收到图文，不需要历史动作或权重。它按照文字故意在不同时间拒答，验的是宿主、时钟和分母，不是智能体表现。协议超时或掉线不是 `INVALID`。

## Test the dialogue (standard library only)

```sh
python -B -I -S scripts/vla_diag_rua_return_smoke.py exercise
python -B -I -S -m unittest discover -s experiments/shared/codex-326-rua-return-smoke
```

This launches a real child process on **synthetic images**. Expect 24 outer questions, 40 requests to the worker (including eight repetitions), `physics: false` and `score: null`. Unlike the [older single-question check](../codex-301-rua-live-entry/README.md#2-qualify-your-physics-stack-before-running-a-participant), this exercises the **split first decision** through a separate executable.

## Test the physical host (organizer only)

Use the [CPU physics stack, assets and environment exports](../codex-301-rua-live-entry/README.md#2-qualify-your-physics-stack-before-running-a-participant) on Linux, with `/usr/bin/python3` available for the worker. Start from the checkout root. Keep outcome files inaccessible to the running host. Verify on a separate checkout with the original pilot controls. Never reuse a spent directory. Keep all private traces out of submissions.

```sh
set -eu
umask 077
TEST=scripts/vla_diag_rua_return_smoke.py
ROOT="$(realpath "$(mktemp -d)")/probe"
PLAN=$(python -B -I -S "$TEST" freeze --out "$ROOT")
printf 'Register before running: %s\n' "$PLAN"
python -B -I scripts/vla_diag_rua_tabletop_participant.py run \
  --plan "$PLAN" --peer "$ROOT/stop326.py" --out "$ROOT/trial"
# Record SEAL independently from the successful final SEALED line.
python -B -I -S "$TEST" verify --plan "$PLAN" --seal "$SEAL" --ledger "$ROOT/trial/ledger.json"
```

The worker always reports the first object in the basket. At the intent question it abstains if A is requested in the basket; otherwise it answers tray, triggering a retry. It always abstains if asked about B. No episode may dispatch B. Expected: eight stops at 280 ticks, eight at 560, 24 of 48 possible grants issued, 24 returned on time, 6,720 ticks independently replayed, 336 simulated seconds and no invented terminal verdict. A missing, late or malformed reply fails the test. A recorded refusal does not remove a position. This check is not a model gate or evidence of visual grounding.
