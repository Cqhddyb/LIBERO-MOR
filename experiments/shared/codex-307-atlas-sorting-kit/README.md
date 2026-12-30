# Paired tabletop sorting: evaluator kit

Use the [exporter](../../../scripts/vla_diag_atlas_sorting_kit.py) from a full checkout with Python 3.10+ (standard library only). It rechecks the recorded evidence and recompiles the task descriptions. It does **not** run a simulator or policy.

```sh
python -B -I -S scripts/vla_diag_atlas_sorting_kit.py --part full
python -B -I -S scripts/vla_diag_atlas_sorting_kit.py --part pilot --export sorting-pilot
python -B -I -S scripts/vla_diag_atlas_sorting_kit.py --part pilot --verify sorting-pilot
python -B -I -S -m unittest discover -s experiments/shared/codex-307-atlas-sorting-kit
```

Use a new destination under an existing parent. `pilot` is the first four planned starts (8 requests), `remaining` the disjoint complement (320), and `full` their ordered union (328). The summary always describes the **whole screen**; `requests` at the top level counts the selected part. `index.json` binds both files per request to their bytes. `screening.json` includes all 180 slots even on the pilot. Compare against the [release](release.json) from a trusted revision. No raw camera data, weights or robot commands are distributed here.

| Surface | Planned starts | Reset rejected | Insufficient motion evidence after reset | Eligible pairs |
|---|---:|---:|---:|---:|
| Main | 45 | 0 | 0 | 45 |
| Kitchen | 45 | 0 | 0 | 45 |
| Living | 45 | 5 | 6 | 34 |
| Study | 45 | 0 | 5 | 40 |
| Total | 180 | 5 | 11 | 164 |

All 175 [reset-qualified starts](../codex-264-atlas-tabletop-sorting/README.md) also passed the two-view check. Require a [robot witness](../codex-267-atlas-tabletop-witness/README.md) in **each** direction from the same reset. A missing witness excludes both directions; it does not prove impossibility. These are four existing surfaces and 90 existing goal meanings, not 328 independent tasks, new rooms, training-disjoint objects or completed policy trials. The [previous inventory](../codex-262-atlas-placement-inventory/README.md) is unchanged.

## Before a policy run

- Add `--identity policy.json --claimed attempts.json` for a [trial-key preview](../codex-257-atlas-policy-entry/README.md). Supply a pinned `policy` revision, `adapter` digest and `reset_seed`, and every prior key, **including uncertain launches**. A single overlap blocks the part. This is not an atomic reservation. Never run `full` after dispatching the pilot.
- Keep BDDL, request records, identities, goal assignments, reset proofs, paths and the screening ledger on the evaluator side. Give the worker only the public instruction and the observations in its declared profile. Recheck the 30-tick reset, terminal state and both RGB commitments on the actual stack. A mismatch is an input failure, not a model error or permission to change the key.
- Retain the 20 Hz / 560-action-tick budget per direction. Report coverage and failures at the original paired starts; do not silently replace missing requests, merge this panel with the older roster or turn `policy_score: null` into zero.
