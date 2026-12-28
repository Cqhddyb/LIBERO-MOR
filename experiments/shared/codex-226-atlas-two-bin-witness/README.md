# Can both assignments of the same two objects be executed?

[Protocol](../2026-12-28-codex-226-atlas-two-bin-witness.md) · [Paired resets and views](../codex-224-atlas-two-bins/README.md) · [Roster](plan.json) · [Pilot](pilot.json) · [Remaining controls](rest.json.gz) · [Card](card.json)

**53 of 60 camera-admitted starts have physical demonstrations in both directions.** The tray and basket are present together. The robot must put one object in each; the two instructions swap which goes where, not the start, seed or pixels. Here `p` is the wooden tray and `r` is the basket. There is no plate. These are checks by a geometry-based controller with privileged state, not results for a learned policy or agent.

| Surface | Both directions | One only | Neither | Eligible paired requests |
|---|---:|---:|---:|---:|
| Coffee table | 13 | 2 | 0 | 26 |
| Floor | 40 | 4 | 1 | 80 |
| Total | 53 | 6 | 1 | 106 |

* **Individual controls:** 112/120 motion witnesses (57/60 A to tray, 55/60 A to basket); 87/90 distinct goal conjunctions witnessed somewhere. The first four are included once. All 120 primary traces and all 120 replays finished, including the eight unconfirmed motions.
* **Paired export:** 106 requests, **82 distinct conjunctions**. Of 15 object pairs admitted on both surfaces, 12 pass both assignments on both surfaces. Those 12 contribute 24 repeated conjunctions across surfaces, not 24 additional semantics. The six one-sided demonstrations remain in the evidence, not in the balanced export. This adds no graphs beyond 224 and is not evidence about a policy’s training distribution.
* **Where the eight attempts fell short:** in all eight, both articles were transported. The first had direct support and met the predicate during ticks 271–280 and 551–560. The second did not maintain both requirements for the last ten ticks. Seven of those second objects were milk cartons. This descriptive check neither establishes a cause nor makes a failed witness unsolvable. No extra settling time or rescue attempt was added.

## Protocol

Following the admitted 30-tick reset, apply two 280-tick segments at 20 Hz with no state edits. The [controller](../codex-031-atlas/robot_witness.py) plans both paths once, then moves A before B. Verify both three-sample bilateral grips, a lift of at least 30 mm and horizontal travel of at least 100 mm per object. Require the native conjunction and direct contact with both assigned receivers, no reversed predicate and no monitored finger contacts throughout the last ten ticks. The A-then-B order is **not** a constraint on a policy.

The [scorer](../../../scripts/vla_diag_atlas_two_bin_score.py) records strict success independently of the support check. Tolerant success requires sustained target predicates, both targets released, at most two robot-contact ticks on the bystander, and at most 10 mm displacement and 10 degrees of tilt. It is not defined as a superset of strict. Both counts were 112/120. No bystander had three consecutive finger-contact samples. All 112 first strict windows had a further 20 observable ticks, and all 112 held. The other eight do not enter that denominator.

## Recount and export

```sh
D=experiments/shared/codex-226-atlas-two-bin-witness
python -I -S "$D/independent226.py" full
python "$D/card226.py"
python -m unittest discover -s "$D"
python "$D/card226.py" --out new-paired-sorting-bank
```

Python 3.10+. The first command needs only the standard library and independently checks logged events. The remaining commands use NumPy and Pillow and also recheck upstream rosters, paired admission evidence and controller revisions. No model, GPU or simulation is needed. Each atom digit encodes the native predicate in bit 0 and direct contact in bit 1. Each finger column is a two-finger contact mask. Event triples are one-based segment-local grip/lift/carry times. The public evidence verifies consistency, **not** the private action tapes, raw states, images or geometric distances. In collection a fresh CPU process replayed the exact float32 tape and compared command bytes, ordered per-tick state hashes and events against the primary run.

Use a fresh output directory. Its `index.json` binds both requests in each pair to their admission and demonstration IDs. Keep that index, the admission evidence, BDDL and scoring metadata on the evaluator side. Send only the instruction and authorized observations to a policy. A new model run needs its own registration and trajectory checks.
