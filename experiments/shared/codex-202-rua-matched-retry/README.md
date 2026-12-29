# Compare controllers at paired hand-backs

[Registration](../2026-12-28-codex-202-rua-matched-retry.md) · [Portable scorer](../../../scripts/vla_diag_rua_crossover.py) · [Question interface](../codex-203-rua-unlabelled-handbacks/README.md)

**First paired shard verified; the full 68-start score is withheld.** The [hold admission audit](../codex-201-rua-outcome-blind-holds/README.md) excluded five whole starts because device ownership changed. The separate 63-start analysis requires 252 verified continuations: two first controllers and two possible retry controllers per start. The first collection checkpoint has 24 reused continuations, [four pilot receipts](pilot.json), and 20 additional retries at five starts ([TBD-VLA](a0.json.gz) and [MolmoAct2](b0.json.gz)). This is 48/252 receipts, **not** 48 successes. Run the reader below for the inventory in your checkout. A reservation is not an execution receipt. Do not infer a planner's score from these alternatives.

These records check the actual command prefix, observations at the return and the new controller's first packet. They do **not** contain the callback IDs and timing needed to reconstruct [individual return obligations](../codex-259-rua-handback-obligations/README.md). Do not convert the number of controller calls into an on-time hand-back rate.

Check the available receipts without issuing any motion, with Python 3.10+ and the standard library:

```sh
D=experiments/shared/codex-202-rua-matched-retry
python -B -I -S "$D/independent202.py" --pilot a9739d0f2f2d3244a72fa62855dfc76816d26a8c12ac635488974acc69cd0c13
```

`missing` counts absent verified receipts in this checkout. It says nothing about whether a job has started and is **never** a reason to repeat an action. All four continuations of a physical start must be accounted for before comparing it.

## Run on your own data

Choose one request at each distinct physical start before seeing outcomes. Run two different controllers on it. Use the [crossover plan and branch schema](../codex-199-rua-crossover-retry/README.md#recount-or-supply-your-own-measured-branches), with one history per source. Add `starts.json`, a list of objects with exactly four lowercase SHA-256 strings per object:

- `start`: identity of the initial world and robot state, unique across the panel.
- `request`: identity of the start **and** requested goal. The evaluator must attest the common goal and initial state; a digest cannot prove them.
- `a`, `b`: the respective original motion receipts (`parent` in `plan.json`) from source `a` and source `b`, each used once.

Use a trusted evaluator, not model-generated histories or labels. From the repository root, with Python 3.10+ and no dependencies:

```sh
V=scripts/vla_diag_rua_crossover.py
PIN=$(python -I -S "$V" freeze my-forks --starts my-forks/starts.json)
# Store the pin independently. Only then collect all three continuations per history.
python -I -S "$V" score my-forks --starts my-forks/starts.json --pin "$PIN"
```

The combined pin binds the pairing as well as the branch plan. A different pairing must not reuse the same pin. Without `--starts` the original unpaired interface and pins are unchanged. This paired design is not valid if you collected multiple requests per start. Do not drop or replace inconvenient requests after seeing their outcomes. An incomplete panel has no score. If a preregistered exclusion applies, report the full result as withheld; label any complete-pair analysis separately with its own frozen input list.

## Interpretation

For each start, **SAME** and **SWITCH** each use `a` once and `b` once, at their respective native block lengths. A start contributes two returned states, not six independent trials. Its difference in successful placements between SWITCH and SAME is −2, −1, 0, 1 or 2. Divide the total difference by twice the number of starts to get the rate difference. The policies use the same total number of skill calls, not necessarily the same time, energy or per-state allocation.

The `paired` fields report the five counts, the change in percentage points and a descriptive 95% percentile interval from 10,000 resamples of **whole starts** (seed 202, nearest rank). A single start has no interval. These intervals describe sensitivity to reweighting this panel, not performance on new tasks. Both endpoints are reported: strict and strict with direct support. A net change of zero can hide large opposite effects; inspect the per-start counts and the HOLD/SAME/SWITCH eight cells.

Run `python -m unittest discover -s experiments/shared/codex-202-rua-matched-retry` to check the CLI and synthetic controls. They are not robot measurements.

## Reconcile the registered study separately

`python experiments/shared/codex-202-rua-matched-retry/card202.py` reports `not_frozen` before hold qualification. It cannot issue tickets. Once the hold ledger, roster and both pilot arrays have been sealed, pass `--pilot <combined-canonical-sha256>`. An incomplete collection reports pending tickets, never an interim score. The completed audit requires every registered hold, both retries, the same observation and prefix, and all required controller clocks. Historical holds without a recorded wall time retain their physical outcome but contribute **no** timing sample. A prior joint-task hold keeps its original ticket as well as the single-goal lookup key.

On a complete, verified panel use `--export NEW_DIRECTORY` for the portable files and the separate unlabeled decision manifest (`questions.json`). Only whole pairs receive paired contrasts. `source:*` slices are different histories, not matched pairs. `outside_prior_crossover` excludes all reused three-branch starts. Recorded times include the replayed prefix of each branch, not an incremental cost of choosing an action. These are physical alternatives, not online planner performance.


## Independent command and hand-back checks

Run `python -B -I -S experiments/shared/codex-202-rua-matched-retry/independent202.py` with Python 3.10+ to verify **only** the 24 reused controller continuations from the earlier studies. Once both pilot arrays have been sealed, pass the external `--pilot` digest to include them and all available registered shards. The reader does not call the simulator, infer missing outcomes, or consult the supervisors. It checks the returned state and RGB commitments, original command prefix, applied block counts, acknowledgements, final partial block, query timing, replay digest and terminal evidence. The wire log records grants and acknowledgements, not an independent hand-back timestamp for every grant. The original executor remains responsible for control ownership and an independent physical replay.

If any eligible continuation is missing, the only output is inventory and `verified_sensitivity: None`. After complete primary scoring the same command also checks the three-way success cells, paired differences and whole-start reweighting, rescue versus destruction counts and allocation costs. A completed sensitivity analysis still gives no full 68-start score.

## Before moving a queue

`python -B -I -S experiments/shared/codex-202-rua-matched-retry/portability202.py`
reconstructs the **original** 12 paired groups, not a live to-do list. It validates two pilot records, compares both policy contracts, and protects the 24 older and four pilot continuations. Each group binds the exact prior commands, state, role, instruction, two views, first packet, and two eligible retry identities. Reordering the two controllers or substituting a hand-back from the same task is not equivalent.

With NumPy, run the same command without `-S` and add `--implementations` to check the published simulator and adapter bindings and the 124 required asset commitments against the 130-entry reference. This does **not** verify installed files, GPU identity, leases, input parity, or delivery in a real episode. No motion, image, or original private history is included in this check. The old and prospective executors must reconcile attempt records before any transfer. Preserve all locks and in-flight or failed keys. Do not pool host timings across execution layers.
