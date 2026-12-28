# One catalog for witnessed two-object Atlas tasks

[Protocol](../2026-12-28-codex-231-atlas-joint-catalog.md) · [Source records](sources.json.gz) · [Seven-request pilot](pilot.json) · [All counts](full.json) · [Compiler](../../../scripts/vla_diag_atlas_catalog.py)

**680 requests correspond to 320 different goal conjunctions, on 303 object graphs across six workspaces.** Every included request has a prior physical demonstration by a privileged geometry controller and a matching independent replay receipt. These are not 680 semantic tasks, 303 rooms or 680 policy evaluations. This release does not add new trials, change Core or establish what a model saw during training.

## Export the tasks

Run from the repository root with Python 3.10+; the compiler and the second BDDL check need only the standard library. Use a fresh output directory. No checkpoints, rendering, simulator installation or network required.

```sh
V=scripts/vla_diag_atlas_catalog.py
D=experiments/shared/codex-231-atlas-joint-catalog
python -I -S "$V"                         # display counts, no writes
python -I -S "$V" --out joint-tasks       # export and immediately verify
python -I -S "$V" --check joint-tasks     # verify again after copying
python -I -S "$D/audit231.py" full --read-export joint-tasks
```

For a smaller check add `--part pilot` to the compiler, use a separate directory and pass `pilot` instead of `full` to `audit231.py`. The pilot is included exactly once in the full export. The full `index.json` SHA-256 is `8ebffdc9b7a9148a1e280d5d73ddbf6636b6d264314cbc72d9a61b9f5b0e174b`. Each of the 680 numbered folders contains `episode.bddl` and `request.json`. The number is only a position in that export. Use `request_id` to compare runs, and `start_id` to group different goals at the same physical start. **Do not give the policy access to this directory.**

The same data are available in memory:

```python
from scripts.vla_diag_atlas_catalog import catalog

summary, cases = catalog()
for record, bddl_text in cases:
    task = record['task']
    instruction = task['instruction']   # public, with authorized observations only
    # Evaluator only: task['seed'], task['start_id'], bddl_text, record['evidence']
```

This is an evaluator input, **not** a scoring server. Bind the reset to the supplied seed, physical prefix, reset trace and handover state. A BDDL file alone does not guarantee the same start. Use the source-specific controller and measurement conventions below; in particular do not assume all starts pass the same camera gate for a new policy. Register a separate policy protocol and report exclusions rather than removing difficult cases after seeing results. Preserve the two opposite assignments at each split start. The reference demonstrations use 560 ticks at 20 Hz without an intervening reset; the demonstrated object order is not a requirement for a policy.

## What is counted?

| Source and selection | Graphs / starts | Requests | Distinct goal conjunctions in that layer |
|---|---:|---:|---:|
| [Original four workspaces](../codex-120-atlas-evidence-coverage/README.md), plate and second receiver, both directions | 168 | 336 | 180 |
| [Coffee table and floor](../codex-189-atlas-low-robot-witness/README.md), plate and second receiver, both directions | 82 | 164 | 122 |
| [Both objects in one receiver](../codex-221-atlas-shared-receiver/README.md), witnessed only | 74 reused | 74 | 58 |
| [Tray and basket together](../codex-226-atlas-two-bin-witness/README.md), both directions | 53 | 106 | 82 |
| **Union** | **303** | **680** | **320** |

* All 122 goal sets from low-workspace splits already occur on the original workspaces. These add transfer conditions, not new goals. The 58 shared-receiver and 82 two-bin goals are distinct from each other and from those 180 split goals. Hence **180 + 58 + 82 = 320**.
* The common receiver instruction adds no graph or start. It gives 74 of the 303 starts a third request. The other 229 starts each have two. In this catalog only one start is selected per graph. There are 45 unordered pairs of target objects, not 303 pairs.
* Deduplicate by **actual sorted predicates**, not short symbols, wording or a layout number. For instance `ap-br` means A **on** the plate in the original and low layers, but A **in** the wooden tray in the two-bin layer. `ar-br` assigns both objects to the same container. The same goal occurs on one, two, three or four workspaces for 100, 110, 80 and 30 goals respectively. A request-weighted score thus gives some goals four times the weight of others. Report semantic coverage separately.
* By workspace: main 88 requests, kitchen 90, living 88, study 70, coffee table 88, floor 256. An object graph includes its workspace, two targets, receivers and bystander. Neither the workspace counts nor this subset of Atlas are directly comparable with a count of independent tasks in another benchmark.

## Audit the evidence

The export preserves the source compiler's original `status` rather than editing its candidate metadata. The `evidence` object binds it to the witness and replay. `audit231.py` checks the BDDL structure and counts graph, state and predicate identities independently of the summary. To rebuild the projection from the original upstream censuses and recheck their task and replay gates, use Python with NumPy and Pillow:

```sh
python experiments/shared/codex-231-atlas-joint-catalog/sources231.py
python -m unittest discover -s experiments/shared/codex-231-atlas-joint-catalog
```

These are evidence checks, not a new physical replay. Missing one direction disqualifies the pair from this balanced catalog, not the whole task as unsolvable. No clean pass rate, deployment clock, RUA result or claim of zero-shot generalization follows from inclusion here.
