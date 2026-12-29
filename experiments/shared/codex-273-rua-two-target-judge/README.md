# A two-target judge can get the total right and four episodes wrong

[Registration](../2026-12-29-codex-273-rua-two-target-judge.md) · [Results](card.json) · [Host guide / 中文接入](portable.md) · [Replaceable callback](example_host.py) · [Offline checker](../../../scripts/vla_diag_rua_pair_judge.py)

**Compare each verdict against its own ticket. Do not certify a judge on successful demonstrations alone.** Two ways of counting local completion both give 673/700. The rule that remembers any qualifying window in each object's own segment misses two late first placements in the split-bin controls. It also accepts two shared-bin executions that lost the second placement condition by the final window. The errors cancel in the total, not in the trajectories.

The 700 physical records come from the same 175 starts in the [split](../codex-267-atlas-tabletop-witness/README.md) and [shared](../codex-270-atlas-destination-square/README.md) demonstrations. They are **not** new agent trials. The [604 candidate tasks](../codex-272-atlas-square-scorecard/README.md) require a physical witness for each of the four instructions at a start. For validating a judge, keep the other 96 records too. A judge that accepts just one correctly placed object instead of requiring both would pass every selected example, but fail 19 excluded cases.

## Test your own evaluator

Run from the repository root with Python 3.10+ and the standard library. Use a fresh path. No GPU, simulator, model or network access is needed.

```sh
D=experiments/shared/codex-273-rua-two-target-judge
python -B -I -S "$D/bundle273.py" RUA-Two-Target-Judge-273.zip
# After checking the ZIP digest and extracting into a clean folder, run there:
python -B -I -S check_host.py
```

ZIP SHA-256 `c64e74adb6c8e3d3e759769b8d694146483108395741c0c626a8122da1c3cc0a` (7 files, 3,860,625 bytes). First check the example. **Then replace `verdict` in a copy of `example_host.py` with the real host's evaluator and repeat.** Compare three fields independently. No agent report or chosen skill is an input. The [portable guide](portable.md) describes isolated execution, JSON integration and separate input pins. For a **single** placement use [263](../codex-263-rua-judge-conformance/README.md) instead.

## What did the controls detect?

Each cell below gives **false accepts / missed completions** for an intentionally changed rule relative to the indicated field. Do not sum across rules. The two center columns partition the first; they are not more evidence. Synthetic cases check behavior at designed boundaries, not prevalence in the physical population.

| Field and altered rule | All 700 | Selected 604 | Other 96 | Synthetic 13 complete |
|---|---:|---:|---:|---:|
| Strict: final tick only | 0/0 | 0/0 | 0/0 | 2/0 |
| Strict: either object enough | 19/0 | 0/0 | 19/0 | 3/0 |
| Strict: ignore finger contact | 0/0 | 0/0 | 0/0 | 2/0 |
| Strict: substitute synchronized completion | 0/3 | 0/0 | 0/3 | 1/2 |
| Low impact: copy strict | 3/0 | 3/0 | 0/0 | 3/1 |
| Low impact: ignore bystander motion | 3/0 | 3/0 | 0/0 | 2/0 |
| Low impact: sum contact ticks instead of taking the union | 0/0 | 0/0 | 0/0 | 0/1 |
| Synchronized: freeze first at the boundary | 0/2 | 0/1 | 0/1 | 2/1 |
| Synchronized: latch any ten consecutive qualifying ticks per segment | 2/2 | 0/1 | 2/1 | 4/1 |
| Synchronized: refresh the first only on finger contact | 0/2 | 0/1 | 0/1 | 1/1 |

The selected controls reveal **5 of 10** altered rules. All 700 reveal **7 of 10**. The 13 constructed complete trajectories expose all ten individually. Two additional constructed cases end at tick 280 or 559. A host that treats a missing endpoint as a confirmed failure disagrees on both. There are no truncated rows in the physical panel, so this last check is not estimable there.

Native strict, low-impact and synchronized positives are 676, 673 and 673 out of 700, respectively. Strict checks all monitored fingers over the final ten ticks. Low impact checks target release and bystander motion and contact. Synchronized checks both targets' release and direct contact with their destinations. **Neither the diagnostic nor the low-impact count replaces native strict.** The [ordered-skill analysis](../codex-271-rua-subgoal-cache/README.md) separates transient losses, late completions and lasting failures. Here a physical segment boundary is not a callback. The [pre-registered rules](../2026-12-29-codex-273-rua-two-target-judge.md) were tested on known public records, not a blinded sample. Matching them does not establish that the host collected valid sensor data, that a policy understood the instruction or that any deployed judge has these defects.

```sh
python -B -I -S "$D/card273.py"
python -B -I -S -m unittest discover -s "$D"
# Optional: full Hybrid audit, with the other experiments' dependencies
python -B scripts/vla_diag_rua_audit.py --fairness
```
