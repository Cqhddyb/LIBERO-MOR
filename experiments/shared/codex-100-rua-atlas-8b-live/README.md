# Codex 100 · Can the agent complete the whole task and tell when it did?

[Registration](../2026-12-27-codex-100-rua-atlas-8b-live.md) · [Machine-readable card](card.json) · [Historical 2B system](../codex-031-atlas/rua_card.md)

The 8B policy starts **before pickup**. No 099 choice, archived robot state or
answer cache drives the rollouts. This is an Atlas development evaluation of a
local tool agent, not the official RoboRSIBench ASPIRE policy, an open-ended
coding agent, a native VLA score or a test of executable skill transfer.

## Design and evidence

One tabletop, five related starts, two packages, keep/change destination, and
normal/interrupted release. At ticks 0, 140, 240 and 280 the [worker](worker.py)
forwards fresh front and wrist RGB, the measured opening, task, available
update and request history to the offline model. It chooses a package, then a
destination, then retry release or retract, and finally DONE or FAILED.
The [host](online.py) binds requests to their observations; the [physics peer](physical_peer.py)
executes 140 + 100 + 40 steps at 20 Hz lockstep. The fixed motion tools use
[031's calibrated visual estimates](../codex-031-atlas/RUA.md), **not** simulator
poses. In the interrupted condition the host overrides an attempted opening
with closure at steps 221–240. The agent does not see the fault flag.

The independent no-render process replays the commands and checks simulator
states, contacts, gripper and saved request bindings. It does not rerender the
images or infer the replies again. The IPC host never awards physical success.
`strict` requires the final ten goal ticks clear of monitored finger contacts.
`strict20` checks the **next** 20 ticks after achieving a first strict streak,
only when all 20 are available. `tolerant` requires goal maintenance, target
release and minimal collateral effect. It is not guaranteed to include every
`strict` success. See the [observer](../../../scripts/vla_diag_atlas_metrics.py).

## Recount or reproduce

```sh
D=experiments/shared/codex-100-rua-atlas-8b-live
python "$D/card.py"
python -m unittest discover -s "$D" -q
```

Recount reads [start 1](development.json.gz), [starts 0/2/3/4](other_starts.json.gz)
and the 031 receipts, validates identities, timings and replay digests, then
checks `card.json`. No model, CUDA, simulator, raw camera data or services
are needed for this check. The public hashes alone cannot recreate the private
physics logs, camera arrays or weights.

For a new authorised reproduction, use separate trusted launch commands for
[offline inference](../codex-099-rua-atlas-release-feedback/infer.py) and
[physics](physical_peer.py). Both use `CUDA_VISIBLE_DEVICES=""`. The former
requires `HF_HUB_OFFLINE=1`, `OMP_NUM_THREADS=8` and the pinned 030 Qwen3-VL-8B
checkpoint. The latter requires the pinned 031 simulator stack, software EGL
(llvmpipe) and `vision0.json` through `vision4.json` from AT09d-r1. Example
from the repo root (paths are operator-supplied, each peer has its own environment):

```sh
MODEL='["/path/model/python","-u","experiments/shared/codex-099-rua-atlas-release-feedback/infer.py","/path/checkpoint"]'
PHYS='["/path/sim/python","-u","experiments/shared/codex-100-rua-atlas-8b-live/physical_peer.py","--run","/path/fresh-a","--source","/path/vision"]'
python "$D/online.py" /path/new-ledger --model "$MODEL" --physics "$PHYS" --stop 8
```

After the first panel passes, change the physics `--run` to a fresh directory
and `--stop` to 40, keeping the same ledger. The host revalidates and skips
acknowledged trials and stops on unresolved attempts. Never erase a pending
record to force another attempt. Reproduction runs must not overwrite published
receipts. Predictor and simulator can be on different machines. Model service
latency, action-loop blocking (including communication) and time spent on the
post-action declaration have different boundaries.

## Measured outcomes

A cell is a scheduled rollout. Each 8B decision was freshly requested, even
when two histories were identical. The historical 2B reference used 110 fresh
requests and 50 cached decisions; its tool choices and outcomes are comparable
per cell, **not** as a speed comparison or a causal estimate of model size.

| Measure | 2B historical | 8B start 1 | 8B other starts | 8B combined |
|---|---:|---:|---:|---:|
| Correct pick | 40/40 | 4/8 | 32/32 | 36/40 |
| Keep destination | 20/20 | 4/4 | 16/16 | 20/20 |
| Switch destination | 10/20 | 4/4 | 16/16 | 20/20 |
| Strict, normal | 15/20 | 2/4 | 16/16 | 18/20 |
| Strict, interrupted | 0/20 | 0/4 | 7/16 | 7/20 |
| Overall strict (also relaxed and tolerant here) | 15/40 | 2/8 | 23/32 | 25/40 |
| Strict20 / followed | 15/15 | 2/2 | 23/23 | 25/25 |
| Other-object contact run ≥3 | 0/40 | 4/8 | 0/32 | 4/40 |
| Matched, correctly routed release opportunity | 15/20 | 2/4 | 16/16 | 18/20 |
| Fault retry / opportunities | 0/15 | 0/2 | 7/16 | 7/18 |
| Unnecessary normal retry / opportunities | 0/15 | 0/2 | 3/16 | 3/18 |
| Both choices appropriate / opportunities | 0/15 | 0/2 | 4/16 | 4/18 |
| Strict and declared DONE / trials | 15/40 | 0/8 | 4/32 | 4/40 |
| False DONE / DONE | 25/40 | NA (0/0) | 0/4 | 0/4 |
| FAILED / strict | 0/15 | 2/2 | 19/23 | 21/25 |

All 20 interruptions fired. On two 8B trials the intended package was not
held; both remain in the 20-trial fault denominator. Of the remaining 18,
seven were retried and all seven recovered. Three of those choices also
occurred when the corresponding normal release had already worked. Thus only
four pairs showed the desired two-sided response. No 8B action or declaration
was invalid; the 2B baseline had 12 invalid release choices, not 12 legitimate
retractions. The 8B system gained four and lost one normal success, and gained
seven interrupted successes, relative to the 2B reference. Its higher physical
success did not translate into more verified DONE declarations.

40/40 independent CPU replays matched. In 11,200 control steps, 120 skill
segments and 160 fresh model requests, the 8B run used 49,980 input and 500
output tokens. The action loop took 487.124 s wall versus 560.000 s simulated,
including 390.962 s blocked. The final observations and declarations took a
further 109.052 s, including 105.004 s waiting. Neither the wait nor the wall
minus simulation difference is a real-time Pace measurement.
