# 477 · Carry-and-return panel for a Direct or Hybrid participant

**Question:** does the agent grasp the named object, move in the requested direction relative to its neighbor, hold, then return above home *before* lowering? [The controls](../codex-475-atlas-relational-carry/README.md) demonstrate why an endpoint test cannot tell. A start has four instructions but only one physical setup. No reference actions, existing policy, or private recordings are needed to submit your own participant.

### Inspect without a simulator (Python 3.10+, repository root)

```sh
python -B -I -S scripts/vla_diag_rua.py example carry --text
python -B -I -S scripts/vla_diag_rua.py list carry
python -B -I -S scripts/vla_diag_rua.py carry-export 475-01 new-evaluator-directory
python -B -I -S experiments/shared/codex-477-rua-carry-entry/census477.py
```

`example` is **qualification only**. `carry-export` creates four BDDL files and an evaluator manifest; never pass the manifest, physical state or role ID to the participant. The [inventory](census.json) rebuilds the earlier 440 release then adds the accepted quartets, cross-checking requests, seeds, physical specifications and object graphs. The in-memory SQL table enforces unique (start, named meaning) pairs.

| Inventory | Requests | Starts | Surface/object graphs | Named meanings | Work surfaces |
|---|---:|---:|---:|---:|---:|
| Prior 440 | 2,376 | 704 | 534 | 394 | 6 |
| Carry | 64 | 16 | 8 | 8 | 4 existing |
| Union | 2,440 | 720 | 542 | 402 | 6 |

The union includes 252 requests at 79 starts where only the instruction changes. These are **not** 2,440 independent tasks, new rooms, or common model evaluations. No perturbation variants were added to the inventory.

### Submit once

Use the [trusted adapter protocol and simulation profile](../../../docs/vla_diag_rua_start.md). The live path requires the pinned Windows CPU/GLFW runtime and matched first views. The following is a template; replace file names, store and independent configuration digest. Only `run` executes the participant. Use a new plan path and the same permanent, existing store outside the repository. The commands below show Hybrid; omit `--skill motor.py` from **both** lines for Direct. Use `--all` instead of `--group 475-01` for a full first registration, not as an overlapping second run.

```sh
python -B -I -S scripts/vla_diag_rua.py freeze carry --group 475-01 --chunk 10 --upper brain.py --skill motor.py --config CONFIG --plan new-plan.json
python -B -I scripts/vla_diag_rua.py run --plan new-plan.json --pin PIN --upper brain.py --skill motor.py --store PRIVATE
python -B -I -S scripts/vla_diag_rua.py score --plan new-plan.json --pin PIN --evidence PRIVATE/batch-PIN/evidence.json --seal SEAL --out new-report.json --text
```

Replace both occurrences of `PIN` with the digest from `freeze`, `SEAL` with the closed evidence digest. A chunk must divide 280 and contain 1–20 ticks. At 20 Hz this is 14 s simulated time with a 120 s lockstep wall cap. Upper and skill share same-tick camera captures. Only one native seven-float command is applied per tick. Expired grants, an actual switch to Direct, and a switch while loaded are counted separately. The four matrix rows are A toward/away and B toward/away; columns are those same meanings plus no strict completion. Terminal-only, tolerant, wrong object, wrong direction, regrasp, high loss, first completion and loss of completion are separate counts. The full report also has per-trial events.

Preserve the entire ledger on refusal, interruption or unknown execution. Do not change stores, subsets or names to retry. Only complete quartets score. Raw tape stays private. A separate process replays each delivered tape at execution time. `score` rechecks the stored receipts and both task judges; it does not repeat physics or certify an untrusted host. Tests here exercise synthetic transport and closed qualification evidence only; no fresh actor result is claimed.
