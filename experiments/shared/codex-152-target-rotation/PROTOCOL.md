# Same image, different requests; same request, different adaptation

[Protocol and run log](../2026-12-28-codex-152-target-rotation.md) · [Sampling](protocol152.py) · [Training](train152.py) · [Training receipts](training.json) · [Commitments](eligibility.json) · [Three-arm scorer](../../../scripts/vla_diag_target_rotation.py)

A scene swap alone does not withhold a target. The earlier [030 adaptations](../codex-146-supervision-exposure/README.md)
trained on all three requested objects. This separate development panel rotates
which of three objects is **not requested** in the supervised stage. It does not
know which objects the original SmolVLA-LIBERO backbone was trained on.

- **Same frame:** reset one snapshot to the same state and two images. Ask for
  each of the two objects in independent rollouts. Can it grasp the requested
  object first **on both instructions**? Does it finish both strictly?
- **Same request:** repeat the exact request on three distinct snapshots of
  the same backbone. The requested object is withheld (`target_held`), its
  partner is withheld (`partner_held`), or the third object is withheld
  (`both_supervised`). The last two roles are different training controls.
  Compare gains and losses, not just the difference between two success rates.

Roles rotate by request. A role total is **not** the performance of a single
checkpoint. The two directions of a single image pair share that frame; 120
requests use 60 initial packets from only 30 source starts. The three arms are
not independent replications of each other. A missing or changed member fails
the complete score instead of becoming a zero. An absent follow-up is `null`,
not a failed stability test.

## Recompute the eligibility of each pair

From a checkout, use Python 3.10+ and NumPy. No GPUs, training tensors,
weights or simulator needed for this recount. The observer hashes are records
of the experiment; verifying them is not retraining or rerendering.

```sh
D=experiments/shared/codex-152-target-rotation
python "$D/exposure152.py" --export new-inputs
python scripts/vla_diag_target_pairs.py new-inputs/contrast0.json --pin c1173cd7740f4aaf82974e9b9e08dd2c4c4cb49b1abdf9edb35586c6f94fdf36
python scripts/vla_diag_sampled_visibility.py new-inputs/visibility0.json --pin 0e3bc5cf37af4de5ad15cc2acd77258b3a029cddae63d4ef4609d507ff98ef6c
python -m unittest discover -s "$D"
```

Use a new directory each time. Arms 1 and 2 have their own `contrast` and
`visibility` pins in `eligibility.json`. Each arm starts independently from
the same unadapted weights. The 80 demonstrations are selected subsets of
[the reconstructed material](../codex-151-stage-target-holdout/README.md),
not new demonstrations. For each adapted snapshot we check all 4,800 actual
positions and the 80 sampled first frames, with the active camera masks on
the model's loss path. In each source and layout eligible for the same-frame
comparison, ten different training starts show both objects together. This
is evidence of visual input, **not** attention or recognition. Future actions
in a chunk, padding, fit checks and the no-update pilot are not exposures.

## Score a different set of rotations

```python
from scripts.vla_diag_target_rotation import roster, report

# studies = [(visibility_doc, independently_committed_sha256), ...], length 3
requests = roster(studies)  # includes all matched request IDs and their mate IDs
# results[snapshot_sha256][request_id] = verified event dict for that request
card = report(studies, results)  # optional reference={request_id: event, ...}
```

Use the [sampled-view format](../codex-151-stage-target-holdout/README.md).
Each study lists only pairs containing its withheld object. Keep the same
request IDs, template, reset packet digest, geometry, clocks and seed across
arms. The scorer rebuilds the union and requires that all three snapshots were
tested on **every** request, including the two-supervised control not listed in
that arm's holdout pairs. Verify stage completeness and the actual adapter,
sensors, dynamics, resets, command mapping, matched training budget and policy
isolation independently. The scorer cannot attest raw data or causal isolation.

Each event supplies `choice` (`requested`, `partner`, `other`, `none`),
booleans `strict`, `other_run3`, `followed`, `lost`, `endpoint_contact`,
`grasp`, `lift`, `transport`, `carried_clear`, `regrasp`, `partner_terminal`,
and `strict20` (boolean when followed, otherwise `None`). Use the same event
criteria for all arms. See [the development projection](../codex-030-benchmark-execution/factor_rollout_audit.py)
and [binding to the scorer](card152.py). Verify both the event ledger and its
identity before scoring. Publish your fit controls separately. A measurable
change with different target supervision does not identify an architectural
limitation or a zero-shot capability over the model's entire training history.
