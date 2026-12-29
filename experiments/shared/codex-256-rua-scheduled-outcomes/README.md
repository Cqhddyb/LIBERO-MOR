# When a faster camera gives the agent six more chances to answer

[Registration](../2026-12-29-codex-256-rua-scheduled-outcomes.md) · [Verified source runs](../codex-150-rua-live-budget/README.md) · [Transfer card](transfer-card.json) · [Reusable paired reader](../../../scripts/vla_diag_rua_scheduled.py)

**One additional correct `DONE`, four missed successes, one correct `FAILED`.**
Those are the six extra timely declarations under same-frame caching. Both
previously truncated trials now finished successfully, yet the agent called
both `FAILED`. The one newly acknowledged success came from a trial where
the other service had already completed the motion but the answer was late.

These are **the same 16 transfer runs** as in 150, four layouts × two release
conditions × two services. The route through tick 240 was supplied. The
Qwen3-VL-8B-Instruct supervisor chose recovery and issued a separate terminal
report. Recovery decisions matched on all eight pairs. At 20 Hz the simulator
pauses during calls; the 14-second host clock includes camera and terminal
service. This is not an autonomous task score, a continuous-time Pace test,
or evidence that caching improves a model's physical policy.

| Transfer | Repeated reads | Same-frame cache |
|---|---:|---:|
| Complete motion / scheduled | 6/8 | 8/8 |
| Strict / complete | 4/6 | 6/8 |
| Strict on the same six complete pairs | 4/6 | 4/6 |
| Physical strict with all unknowns bounded / scheduled | [4,6]/8 | 6/8 |
| Confirmed strict **before** deadline / scheduled | 4/8 | 6/8 |
| Accepted report / scheduled | 2/8 | 8/8 |
| Strict and timely `DONE` / scheduled | 0/8 | 1/8 |
| Successful motion called `FAILED` / strict with accepted answer | 1/1 | 5/6 |
| False `DONE` / accepted `DONE` | NA (0/0) | 0/1 |
| Returned / issued grants | 216/216 | 220/220 |

The arms agree on **all six** fully observed pairs. Two repeated-read
motions stopped at ticks 255 and 260. Their unobserved endpoint labels
cannot be replaced by failure, the other arm, a planned branch or a late
reply. The physical net difference over the eight scheduled pairs ranges
from 0 to +2 successes (0 to +25 percentage points). In contrast, the
difference in *verified strict completions before the deadline* is exactly
+2/8. These are different questions. Neither is an inference about new tasks.

The [two development pairs](development-card.json) are separate: both
services had 1/2 physical successes. Do not add them to the transfer count.
Wall, simulation, frame service and blocking waits are reported separately;
the arms executed different amounts of work. For equal-work timings see the
[original matched comparison](../codex-150-rua-live-budget/README.md).

## Offline kit

Two Python versions built the same 14-member ZIP, 66,462 bytes, SHA-256 `d2a49818274f0ce0fd0b9f67c42aa909eb559b2c776f79686bb57eeb44a9e278`.

```sh
python -B -I -S experiments/shared/codex-256-rua-scheduled-outcomes/bundle256.py --out RUA-Scheduled-256.zip
# After verifying and extracting the ZIP to a fresh directory:
python -B -I -S check_scheduled.py verify
```

Use `plan`, `ledger` and `grade` for a new pair of services. See the [English and Chinese guide](portable.md). The verifier uses Python 3.10+ with the standard library only; it does not certify the raw simulator.

## Recompute or use your own trials

```sh
D=experiments/shared/codex-256-rua-scheduled-outcomes
# Rebuild from the original evidence and its validators (NumPy and Pillow).
python -B "$D/project256.py"
# Independent, stdlib-only enumeration on the pinned projection.
python -B -I -S "$D/independent256.py"
python -B -S -m unittest discover -s "$D"
python -B -S scripts/vla_diag_rua_scheduled.py "$D/transfer-plan.json" "$D/transfer-ledger.json" \
  --plan-pin 50fc1d4ce2872d162385f732738eaade5bcc5b1f6d075e1f8b4dc6f4b067cc3a \
  --ledger-pin da5fea15cc068e0146b5964d908202bcc0e95419b1d044c883ad4ef46a9749b6
```

The [integration contract](portable.md) describes the inputs, clock boundary,
missingness rules and interpretation. `project256.py` verifies the retained
source evidence; a new ledger requires **its own independent physical verifier**.
The portable reader checks binding and accounting, not the robot or the judge.
