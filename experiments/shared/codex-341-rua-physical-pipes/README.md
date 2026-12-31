# A working hand-back can arrive after target contact has already ended

[Study log](../2026-12-31-codex-341-rua-physical-pipes.md) · [Registration](contract.json) · [Audit](read341.py) · [Card](card.json) · [Per-tick commitments](physical.json.gz)

The physical **interface passed**. The placement **did not**. These are the first two known training inputs of a small [visual rule](../codex-339-rua-visual-handover/vision339.py), not a held-out policy test. Both ask for butter on a plate, beside macaroni. The visual fit included both initial images. Butter also occurred in the motion demonstrations. No new model, OOD score or leaderboard entry. The [unseen-object exclusion](../codex-340-rua-unseen-pair/README.md) stands.

## What did changing control authority actually change?

| Observed event | Layout 0 | Layout 2 |
|---|---|---|
| Direct vs fixed | Identical commands throughout | First different command at index 140 |
| Whole-window hybrid C vs early takeover D | Identical commands throughout | Same direct request at 150. C switched at 160, D at 150. Writers differed on 10 ticks; commands on 15. |
| First stable grasp | All four: step 91 | All four: step 91 |
| Last physical contact with butter | All four: step 100 | All four: step 100 |
| Robot contact with other objects | None | Fixed B: 21 steps on basket. A, C, D: none. |
| Strict / tolerant placement | 0/4 / 0/4 | 0/4 / 0/4 |

A command at zero-based index *t* produces the measurement at one-based step *t+1*. All eight runs show both-finger contact at steps 89–100 and no robot contact with the target afterward. The gripper was still commanded closed through step 220. Even the earliest differing command in layout 2 followed 40 steps without target contact. No goal predicate was reached, so `strict20` has **no eligible denominator**, not eight failed follow-ups. These observations do not establish the cause of lost contact, whether the object was lifted or whether an earlier intervention would succeed.

On layout 2 the fixed arm touched the basket at steps 210–220 and 231–240. This is not a large measured displacement (maximum 1.53 mm and 1.21°); it exceeds the two-step brief-contact allowance. Neither mixed arm showed these contacts. Moving the takeover 0.5 simulated seconds earlier did not rescue a placement. No inference across tasks from this calibration.

## Physical transport receipts

- [Host source](source341.py) checks elapsed MuJoCo time against 20 Hz and the dispatch count, disallows implicit camera observations, renders one new pair and binds the images to the state before delivery. It uses [the equal-access host](../codex-333-rua-open-control/one_read333.md) and two fresh [worker processes](worker341.py) per arm. These trusted processes receive fitted parameters and the public packet, not a security sandbox. Each role returns its own continuous float32 commands. No use of one role's output as the other's input.
- Eight independent online processes plus eight independent physical replays, 2,240 steps each way. Each online arm used 28 image pairs: **224 acquisitions, 448 actor replies**, all 143 grants returned as scheduled, 139 with further action time. All 262 common-prefix comparisons matched across the 12 arm pairs. These comparisons reuse observations. There are only two reset contexts.
- Control took **30.169 s** in total for **112 simulated seconds**. Packet preparation 7.429 s (including 7.365 s camera and acquisition checks), waiting for both workers 2.267 s, dispatch 20.444 s and remainder 0.030 s. Figures rounded independently. Pre-control checks, worker launch and shutdown, and replay are separate. This is lockstep timing with small fitted controllers, not a throughput claim or comparison to a double-read arm.

## Verify without running a simulator

Python 3.10+ and NumPy at repository root. Do not rerun acquisition.

```sh
D=experiments/shared/codex-341-rua-physical-pipes
python -B -I "$D/read341.py" "$D/physical.json.gz" --seal bd39c8d3c6d8bd66b5b0d28e3e9375cee70f3a44d0542c3018a889918f02f408 --card "$D/card.json"
python -B -I -m unittest discover -s "$D"
```

The reader verifies grants, first deliveries, channel and physical prefixes, replay commitments, event traces and clock arithmetic. Contact codes use the two finger bits plus bit 4 for robot contact. Raw pixels, fitted arrays, commands and absolute poses are not supplied. The private evaluator also regenerated both proposals at all decision points and checked the applied tapes and measured hand positions against replay. The public file alone cannot prove the renderer or reconstruct those arrays.
