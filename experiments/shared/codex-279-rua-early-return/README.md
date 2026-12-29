# A valid hand-back can interrupt a successful skill

[Registration](../2026-12-29-codex-279-rua-early-return.md) · [Host](../../../scripts/vla_diag_rua_early_return.py) · [Assignment](plan.json.gz) · [Card](card.json) · [Original action controls](../codex-252-rua-learned-command-fidelity/README.md)

**Do not score a skill as complete because it returned control or sent an open command.** All 126 changed branches returned the grant and rejected a stale write. Yet the command-only rule lost 14 original strict successes and gained two. All 14 losses occurred when it cut off the skill **before** the original trajectory first satisfied ten strict ticks. The comparison uses fixed recordings, not new policy predictions.

## What changed

Reuse the same 63 screened starts and one assigned single-object instruction per start for both sources. Five other pairs remain excluded; no result for the original 68. These are four workspaces and previously observed outcomes, not a held-out evaluation or a random sample of Atlas. Preserve the same initial state, 20 Hz and 280 ticks (14 simulated seconds) for each branch:

1. **Continue:** reuse the verified original motion and its physical endpoint.
2. **Opening:** delegate until three consecutive positive gripper commands, then three consecutive negative ones. Zero breaks a run. Test only acknowledged commands. This signal does not establish contact, grasp or physical release.
3. **First strict:** a separate evaluator returns control after the first ten consecutive goal-satisfying ticks with no monitored finger contact. This uses privileged information. It is neither a deployable policy nor an upper bound. It does not stop the clock or decide the score.

On hand-back, the direct writer commands six positive zeros and repeats the exact last gripper value for every remaining tick. This is not locking the joints. The skill and direct writer use the same continuous float32 action format. No event means no change. Neither rule first fired at tick 280. There were 102 changed opening branches, 24 changed judge branches and 126 unchanged branches reusing their original outcomes. The 126 new branches used the [Hybrid bridge](../../../scripts/vla_diag_rua_hybrid.py); a second process independently replayed the transmitted commands without that bridge. Both matched on the full state sequence and verdict, and each original state prefix matched through its own hand-back. Verification replays are not more trials.

## Outcomes on all 63 starts per source

| Recorded skill | Control | Early | Final strict | Kept / lost / gained / neither vs continue | Low impact | Ever strict | Lost by end | Held 20 / followed | Other run ≥3 |
|---|---|---:|---:|---|---:|---:|---:|---:|---:|
| TBD-VLA | Continue | — | 8 | — | 8 | 10 | 2 | 8/9 | 31 |
| | Opening | 40 | 1 | 1 / 7 / 0 / 55 | 1 | 1 | 0 | 1/1 | 22 |
| | First strict (judge) | 10 | 10 | 8 / 0 / 2 / 53 | 10 | 10 | 0 | 9/9 | 31 |
| MolmoAct2 | Continue | — | 13 | — | 11 | 14 | 1 | 14/14 | 31 |
| | Opening | 62 | 8 | 6 / 7 / 2 / 48 | 9 | 8 | 0 | 7/7 | 19 |
| | First strict (judge) | 14 | 14 | 13 / 0 / 1 / 49 | 13 | 14 | 0 | 14/14 | 30 |

* The opening signal occurred **before** the original first strict window ended in all 10 and 14 cases where that window existed. Another 30 and 48 openings had no such window in the original. The two gains for MolmoAct2 were late arrivals after the hand-back: one original never reached strict, and the other reached it only later and then lost it. **Neither gain preserved an already successful prefix.**
* The judge-timed hold preserved all original strict endpoints and avoided two late losses for TBD-VLA and one for MolmoAct2. All three original losses came **after a passed 20-tick follow-up**. This small control shows that the remaining commands can matter. It does not show an agent can infer the right time.
* No observed loss under opening does not mean good retention: far fewer paths ever reached strict. Low impact checks target release and collateral contact, displacement and tilt; it is not a superset of strict. A trajectory with fewer than 20 further ticks receives no follow-up verdict. See `arms.*.early` for the actually changed subset, including original outcomes on those same starts; do not use these outcome-dependent subsets for a leaderboard.

## Recount without GPU, simulator or weights

Run at the repository root with Python 3.10+. The first three commands need only the standard library. The last also tests synthetic continuous commands using NumPy.

```sh
D=experiments/shared/codex-279-rua-early-return
python -B -I -S "$D/audit279.py"
python -B -I -S "$D/card279.py"
python -B -I -S "$D/test_audit279.py"
python -B -I -m unittest discover -s "$D"
```

`card279.py` requires agreement with the [separate slot-based reader](independent279.py). The public files bind command and state digests and let readers recompute event counts, not replay undistributed tapes or certify a new system. For a different controller, test its wire and reset parity first, keep the original action log private, use `Opening.observe()` on acknowledgements, and compare against continuation at the **same** horizon. `drive()` is a trusted fixed-tape control, not an API for giving the policy the judge. Do not call it with new predictions from an agent that should be independently evaluated.
