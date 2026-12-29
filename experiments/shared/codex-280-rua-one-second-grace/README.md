# Can one more second of skill motion prevent premature hand-back?

[Registration](../2026-12-29-codex-280-rua-one-second-grace.md) · [Original and immediate results](../codex-279-rua-early-return/README.md) · [Portable checker / 中文接入](portable.md) · [Full card](card.json) · [Timing rule](../../../scripts/vla_diag_rua_grace.py)

**One extra second restored only 1 of 7 interrupted TBD-VLA successes and 2 of 7 interrupted MolmoAct2 successes.** This does not grant the robot an extra second. At 20 Hz the skill gets 20 more commands and the direct hold gets 20 fewer. All three arms run 280 ticks. We selected one delay after seeing the earlier results, did not search over delays, and made no new model predictions. This is a timing control, not a new autonomous RUA score.

## Matched results

Same 63 screened starts and one assigned goal per start for each source, with the five excluded pairs still absent. The three numbers in a cell are **continue / return on opening / return 20 ticks later**. Original motion and immediate return are read from existing records; the new comparison is paired by request, not by marginal success count.

| Recorded skill | Strict /63 | Low impact /63 | Ever strict /63 | Lost by end | Held 20 / observed | Other run ≥3 /63 |
|---|---:|---:|---:|---:|---:|---:|
| TBD-VLA | 8 / 1 / 2 | 8 / 1 / 2 | 10 / 1 / 2 | 2 / 0 / 0 | 8 of 9 / 1 of 1 / 2 of 2 | 31 / 22 / 26 |
| MolmoAct2 | 13 / 8 / 10 | 11 / 9 / 9 | 14 / 8 / 10 | 1 / 0 / 0 | 14 of 14 / 7 of 7 / 10 of 10 | 31 / 19 / 19 |

| Three strict bits in that order | 000 | 001 | 010 | 011 | 100 | 101 | 110 | 111 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| TBD-VLA | 55 | 0 | 0 | 0 | 6 | 1 | 0 | 1 |
| MolmoAct2 | 48 | 0 | 0 | 2 | 5 | 2 | 0 | 6 |

* `101` counts restored successes. `100` counts successes still interrupted by both return rules. `110` counts previously retained successes subsequently lost: none here. The two MolmoAct2 successes gained under immediate return remained successful (`011`). There were no `001` successes. The two additional strict successes for MolmoAct2 did **not** increase its low-impact count; the low-impact labels did not change between the two hand-back rules.
* First opening occurred in 40 TBD-VLA and 62 MolmoAct2 traces. The others continued unchanged (23 and 1). None timed out waiting for the extra 20 commands. On the changed paths, hand-back occurred on ticks 80–259 and 63–239, respectively. All 102 grants returned successfully and all stale writes were refused. Of the final strict successes, 2/2 and 9/10 first reached the strict window at or before the delayed return. One MolmoAct2 success reached it afterward. This does not establish that it stayed successful throughout.
* Strict requires ten final ticks of goal satisfaction without monitored finger contact. The further 20-tick check starts at the *first* such window; unavailable follow-up is not a failure. The bystander column counts a run of at least three consecutive ticks. Low impact separately checks goal maintenance, target release and bystander contact and motion. Fewer late losses can simply reflect fewer initial completions.

## What was held fixed

The only trigger input is the executed gripper channel: three consecutive positive commands followed by three consecutive negative commands. Zero interrupts a streak. The delay runs once from confirmation; further gripper changes do not restart it. The new writer then applies six positive zeros and repeats **the value at the delayed boundary**, not the earlier opening value. The original last 20 skill commands before this switch are not a pause. A motion change can affect both the arm and the gripper. This intervention does not isolate the effect of time alone.

Each changed branch has one real Hybrid simulation and one independent non-Hybrid replay. The source-side check compared command bytes, every state through the original hand-back prefix, and the full trajectory with its replay. Replays are checks, not additional trials. The 63 starts reuse the earlier sample, not the full 68 or an unrestricted task population. The evaluator-only timing reference in 279 remains separate from the three non-privileged arms.

## Reproduce and test another implementation

```sh
D=experiments/shared/codex-280-rua-one-second-grace
python -B -I -S "$D/verify280.py"
python -B -I -S "$D/test_panel280.py"
python -B -I -S "$D/bundle280.py" RUA-Timing-280.zip
```

The standalone archive contains **36 files, 559,471 bytes**, SHA-256 `228f84ac210bf6896911b502c0158c75b599d378b5d5ae1088b0412c583dcf8e`. It has no model, renderer or raw private trajectory. In a fresh directory `python -B -I -S verify.py` independently reconstructs both reports from public commitments and event summaries. The [external checker](../../../scripts/vla_diag_rua_timing_panel.py) instead accepts the user's own logs. Its [synthetic fixture](fixture280.py) deliberately ties all three scores at 2/4 while changing the successful cases. Follow the [format guide](portable.md). Python 3.10+ standard library suffices; `test_grace280.py` separately exercises the continuous host and requires NumPy.
