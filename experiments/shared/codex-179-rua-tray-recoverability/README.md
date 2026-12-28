# Could the final action have rescued the transfer?

[Registration](../2026-12-28-codex-179-rua-tray-recoverability.md) · [Live trials](../codex-176-rua-tray-hybrid/README.md) · [Frozen history and branch keys](freeze.json) · [Counterfactual ledger](branches.json.gz) · [Card](card.json) · [Public scorer](../../../scripts/vla_diag_rua_rescue.py)

**Changing only the last action could recover 11 of the 19 transfer failures.** The other eight came after a wrong pickup. Neither last action fixed those cases. No earlier pick or destination decision was replaced. This is a comparison of physical continuations after the *observed* decisions, not a new agent rollout, new policy training or a guarantee for any other menu.

## Why a constant action can win on success rate

Both choices have the same 40 remaining simulation ticks. `RETRY` takes direct control for 20 ticks to open in place, then delegates a 20-tick retreat. `RETRACT` delegates all 40 ticks, maintaining the current grip. All branches end at tick 280. The change is the **whole last maneuver**, not just the sign of a finger command.

| Transfer, same upstream choices | Normal strict | Blocked strict | Total strict | Strict on both sides | Feedback rule / eligible pairs | Ticks under direct control¹ |
|---|---:|---:|---:|---:|---:|---:|
| Observed 8B choices | 28/32 | 17/32 | 45/64 | 17/32 | 17/28 | 340 |
| Force `RETRY` | 28/32 | 28/32 | 56/64 | 28/32 | 0/28 | 1,280 |
| Force `RETRACT` | 28/32 | 0/32 | 28/64 | 0/32 | 0/28 | 0 |

¹ Per scheduled request, summing across the 64 requests for each alternative. These ticks **replace** delegated control, not extra simulated time. There are always 2,560 final ticks across those requests. The two forced rows reuse measured continuations; their wall times are not measured policy times. Tolerant counts matched strict. The same eight requests had `other_run3` under both actions.

- In 28 normal trials **both** actions worked. In 28 blocked trials **only** `RETRY` worked. There were no `RETRACT`-only successes. In eight trials neither worked. Switching every observed decision to its opposite would gain 11 and lose 17, not just gain 11.
- The paired feedback rule explicitly requires `RETRACT` after clean release and `RETRY` if still holding the requested package after the interruption. Both sides must share a verified prefix and choose the correct route. The rule measures **selective intervention**, not the only physically valid strategy. A fixed retry can achieve 56/64 here without reading feedback. It cannot pass even one of those 28 two-sided action checks. This panel alone cannot establish that an always-retry agent is unsafe, slower or worse at the physical task.
- The 64 transfer requests share eight starts in the kitchen and study. They are not independent rooms. Development is separate: observed 14/16, forced retry 16/16, forced retract 8/16; 6/8 eligible pairs met the feedback rule. These exploratory controls were registered after inspecting the original live results.

## What required physics?

The [source check](source179.py) binds requested and applied 7-channel float32 tapes, state histories and held objects. Grouping does **not** use the verdict. Different instructions can lead to the same motion; we always judge the requested object. The [scheduler](freeze179.py) matches both normal and interrupted cases, including failures. All normal controls matched the [previous fixed motion](../codex-175-rua-tray-transfer/README.md) for the selected route.

| Split | Requests | Distinct hand-backs | Distinct motions, two per hand-back | New tails | Tape-only rejudgments | Task judgments: original / new tail / rejudged |
|---|---:|---:|---:|---:|---:|---:|
| Development | 16 | 16 | 32 | 16 | 0 | 16 / 16 / 0 |
| Transfer | 64 | 56 | 112 | 53 | 6 | 64 / 58 / 6 |

Of the 144 unique motions, 75 were already executed. The [runner](forks179.py) replays the first 240 ticks from the original tape and checks hand-back evidence before generating a missing suffix. A known motion missing a particular goal judgment gets a tape-only check instead. Each of the 75 supplemental jobs has an independent CPU replay with no policy, servo or renderer. The 69 new suffixes consumed 2,760 controlled ticks. The 17.522 s of recorded suffix wall time include observation bookkeeping but not the prefix, setup or replay. No planner was called. Do not add these results or times to the live panel.

## Use the check

Python 3.10+, NumPy and Pillow, from the repository root. Export into a new directory:

```sh
python experiments/shared/codex-179-rua-tray-recoverability/card179.py --export rescue-example
python scripts/vla_diag_rua_rescue.py rescue-example/transfer.json
python -m unittest discover -s experiments/shared/codex-179-rua-tray-recoverability
```

For a different policy, freeze `registered` (one key per planned normal/interrupted pair) **before** measuring. Use the exported `pairs` schema. Within each side verify both action outcomes from the same actual hand-back, including the requested prefix, executed commands and states, current hold, horizon and goal. Derive `eligible` from the independently verified paired opportunity; keep ineligible requests. Set `selected` to `direct`, `delegate` or `invalid` and preserve the observed result. Missing physics is not a negative outcome. The scorer rejects incomplete rosters and inconsistencies with an executed legal choice. It does not itself authenticate telemetry or infer eligibility from a terminal success.

Read `scheduled.all` before `opportunities`. `outcome_types` gives the four strict outcome combinations. `observed_to_fixed` compares constant choices to the factual choice; `observed_to_opposite` compares flipping each legal choice. An increase in `other_run3` means **more** contacts, not a gain in quality. A rate with no opportunities is `null`. Keep these checks separate from [whether the observer recognized success](../codex-178-rua-equivalent-update/README.md).
