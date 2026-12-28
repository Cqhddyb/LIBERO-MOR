# Did the agent take over at the right time?

[Registration](../2026-12-28-codex-186-rua-takeover-budget.md) · [Observed decisions](../codex-176-rua-tray-hybrid/README.md) · [Verified alternative actions](../codex-179-rua-tray-recoverability/README.md) · [Scorer](../../../scripts/vla_diag_rua_takeover_budget.py) · [All quotas](card.json)

**The 8B planner took over 17 times. All 17 improved the requested outcome. It missed 11 more chances.** The two findings require both outcomes at each hand-back, including those on which the planner chose not to intervene. They are not a comparison with an autonomous direct controller.

## Hold the number of takeovers fixed

A pair consists of a normal release and an interrupted one. Keep the planner's original pickup, destination and physical history up to tick 240 on **each** side. Charge the remaining 40 ticks once. `RETRACT` delegates all 40. `RETRY` opens directly in place for 20 ticks and delegates 20. We charge direct control separately from elapsed simulation time, which never increases.

| Kitchen and study transfer | Takeovers | Direct ticks | Strict successes out of 64 |
|---|---:|---:|---:|
| Always delegate | 0 | 0 | 28 |
| Swap which side was retried within each pair | 17 | 340 | 28 |
| Uniformly allocate 17 retries across all 64 positions | 17 | 340 | 35.4375 expected |
| Preserve retries per pair; choose either side equally | 17 | 340 | 36.5 expected |
| **Observed live choices** | **17** | **340** | **45** |
| Always retry | 64 | 1,280 | 56 |

Only the observed row is live. Every row uses the same **2,560** final simulation ticks across the 64 requests. Equal tick cost does not imply equal inference time. The 32 transfer pairs share eight starts. Four pairs had wrong upstream choices. Retrying could not rescue either side of those pairs. On the other 28 pairs, either action worked after a normal release; only retry worked after the interruption. The planner retried **only** on the interrupted side in 17 of those pairs, and on neither side in the other 11. It never retried on both sides. So the observed count reached the maximum possible **at its actual quota**. The remaining failures are still failures. Do not interpret that bound as proof of optimal planning or of which sensor the planner used.

| Slice (do not add) | Positions | Retries | Strict: delegate / observed / direct | Range at observed quota | Equal side expectation within pairs | Other contact ≥3 ticks, all allocations |
|---|---:|---:|---:|---:|---:|---:|
| Development, all eligible | 16 | 6 | 8 / 14 / 16 | 8–14 | 11 | 0 |
| Transfer, scheduled | 64 | 17 | 28 / 45 / 56 | 28–45 | 36.5 | 8 |
| Transfer, eligible subset | 56 | 17 | 28 / 45 / 56 | 28–45 | 36.5 | 0 |

Tolerant results agree with strict here. The paired and unrestricted ranges at these quotas happen to coincide. These are exploratory calculations after the live experiment and its branch audit. They use separate judgments of the requested goal even if multiple requests led to the same motion. They do not add sensor calls, planner calls or physical trials.

## Apply to your own verified forks

Python 3.10+ from the repository root. For the archived export install NumPy and Pillow. Use a fresh directory. The external scorer itself uses only the standard library.

```sh
D=experiments/shared/codex-186-rua-takeover-budget
python "$D/card186.py" --export release-example
python scripts/vla_diag_rua_takeover_budget.py release-example/transfer.json
python -m unittest discover -s "$D"
```

Use the [registered release pair format](../codex-179-rua-tray-recoverability/README.md#use-the-check). Freeze the roster first. Independently verify each prefix, both continuations, their tick costs, action selection and physical judgments **before** submitting the projection. The CLI checks consistency, not raw physics or worker identity. Invalid actions have no established binary cost, so the quota comparison stops; report them separately with the [release scorer](../../../scripts/vla_diag_rua_rescue.py). Missing pairs are never silently dropped. No eligible pairs means no conditional score.

For each event separately, start with all-delegate count `B`. Each position has change `d = event(direct) - event(delegate)`. For **exactly** `k` retries among `n` positions:

- `curve[k]`: add the smallest or largest `k` changes to `B` for the two bounds. The uniform allocation expectation is `B + (k/n) × sum(d)`, returned as an exact rational. `fixed_total` is this entry at the observed `k`.
- `fixed_by_pair`: keep each pair's original retry count. With one retry, compare the two possible sides. With zero or two, there is nothing to exchange. Sum the smaller counts, larger counts, and equal-weight averages respectively. `swap_all` exchanges the two decisions in every pair.

These are bounds on **event counts**, not a joint policy or confidence intervals. In particular more `other_run3` means more sustained contacts, not a better score. The uniform references are mathematical averages over the measured choices, not executed random policies. They assume neither independent tasks nor a repeatable effect on new layouts.
