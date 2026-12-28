# A tie in on-time counts need not mean the same trials finished on time

[Registration](../2026-12-28-codex-223-rua-budget-parity.md) · [Source control](../codex-188-rua-live-learned-handoff/README.md) · [Deadlines and roster](plan.json) · [Paired timing card](card.json)

**An illustrative tie:** at a deadline of 25.336 seconds, both writer paths would place **19 of 30** observed final acknowledgements inside the budget. Only **15** requests are in both sets. Four are Direct-only, four delegated-only and seven outside both. The deadline is within the largest-disagreement interval for cut 145, **selected after inspecting the curve**. It is not a proposed leaderboard threshold. There were no actual timeouts in the screened controls under the real 120-second guard.

## What the timing comparison holds fixed

Each pair uses the same learned controller and reset, input packets, predicted blocks, sent slices, actual commands, states and physical verdict. DD means direct throughout; SD delegates the first segment before returning to direct. Neither path is an autonomous tool selector. We measure **host window opening through final command acknowledgement**. Do not add model wait, camera time or a second clock to this elapsed interval.

One registered panel had 32 requests. The two device-check exclusions still remove whole groups 4 and 16. The other 30 requests each contribute two different schedules. Do not count them as 60 independent tasks or infer that delegation caused the timing variation. This is a reanalysis of 188: **zero new decisions and zero new physical trials.**

| Boundary (ticks) | Matched queries | Delegations returned | Direct faster / delegated faster | Median SD − DD | Median absolute difference | Largest number split by one deadline |
|---|---:|---:|---:|---:|---:|---:|
| 140 | 840 | 420 | 16 / 14 | +10.457 ms | 185.079 ms | 6/30 |
| 145 | 870 | 450 | 14 / 16 | −9.027 ms | 192.896 ms | 8/30 |

The sign of the median is not stable across schedules. The within-pair absolute gaps are much larger. At both boundaries, DD ran earlier in the execution order on 22/30 requests, not on half. By run order the median SD − DD was +0.461 ms (DD first) vs +152.480 ms (SD first) at 140, and +15.459 ms vs −36.457 ms at 145. These are descriptive, not randomized effects.

**Fixed checks:** at 14 s (280 simulation ticks at 20 Hz) neither path's recorded acknowledgement fits on any request. At 28 s both fit for all 30. At the original 120 s guard both also fit for all 30. This says nothing about whether a robot would succeed with a shorter live timeout or with continuously advancing physics. For a real deadline experiment, see [camera cost and timed declarations](../codex-150-rua-live-budget/README.md).

**Full sensitivity curve:** the host requires a positive time balance, so an elapsed time exactly equal to the deadline does not fit. If x < y are the elapsed times in nanoseconds, the integer deadlines that separate them are `[x + 1, y]`. The sweep includes every such interval. The peak at 145 occurs only from 25.332165373 to 25.340334991 s inclusive (about 8.17 ms wide); four intervals reach the peak at 140. The card publishes *all* peak intervals and all per-pair durations. A worst-case threshold is not a live failure rate.

## Reproduce or audit a new interface

From the repository root with Python 3.10+, NumPy and Pillow. No checkpoint or simulator needed. The independent recount uses the standard library only and reads the original compressed receipts, not an exported projection.

```sh
D=experiments/shared/codex-223-rua-budget-parity
python "$D/parity223.py" full
python -I -S "$D/independent223.py" full
python -m unittest discover -s "$D"
python "$D/parity223.py" full --out new-timing-example
python scripts/vla_diag_rua_budget_parity.py new-timing-example/plan-145.json
python scripts/vla_diag_rua_budget_parity.py new-timing-example/plan-145.json --pin bb06b7edff23b1250350b37c7d6d5709b69fe6897469e45f40004314589de9e8 --records new-timing-example/records-145.json
```

The export directory must not already exist. For another integration use the exported documents as schema examples, **not as your results**:

1. Before collection, fix one schedule, positive integer deadlines including the actual guard, and the ordered pairs. `condition` must commit to the same task, reset, policy revision, observation and cache contract, judge, execution limits and host clock scope. Allocate distinct DD/SD ticket hashes and record which runs first. Save the digest printed by the plan-only command independently of the results.
2. After independent validation, supply one pair of records per plan entry in the original order. `wire` is the [live command host](../../../scripts/vla_diag_rua_live_handoff.py) receipt. `physical` must contain the applied-command hash, state history hash, final state hash and your physical evidence including the verdict. `replay` is the digest of that record after independent replay. `admitted` is a trusted evaluator assertion, never a field provided by the agent. Keep the original exclusions visible outside the timing subset.
3. Check the original pin against the collected projection. A missing arm, different schedule, unreturned grant, changed packet, command or replay prevents certification. Do not silently delete the disagreement or retry an uncertain command. The helper checks consistency; it cannot authenticate a dishonest host, hardware isolation, clock calibration or unreported sensor access.
