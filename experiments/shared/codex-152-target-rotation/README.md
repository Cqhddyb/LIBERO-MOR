# Seeing the object is verified; a holdout effect is not identified

[Design and integration](PROTOCOL.md) · [Run log](../2026-12-28-codex-152-target-rotation.md) · [Before evaluation](eligibility.json) · [Pilot](pilot.json) · [Remaining six shards](validation.json.gz) · [Card](card.json)

**Do not report zero-shot SR from this run.** We verified the withholding
and training images, but none of three adapted policies passed its own
training controls. Even when **both** objects in the test pair were targets
of supervision, the adapted models recorded no strict successes. The floor
is not specific to asking for a withheld object.

## Did each adaptation work on its training examples?

Every run used its assigned 80 demonstrations, 4,800 distinct positions and
300 updates, with matched temporal offsets and flow noise. Each started at
the original A0, not another arm. On the eight preselected in-sample controls
per arm, the average fixed-noise loss went down. The second requirement was
at least six first stable grasps of the requested object. Neither a lower
loss nor those eight examples were used for checkpoint selection.

| Object withheld from supervision | Initial → final loss | Train first correct | Validation first correct | Validation strict | Other contact ≥3 consecutive ticks |
|---|---:|---:|---:|---:|---:|
| Alphabet soup | 2.0393 → 0.3972 | 1/8 | 7/120 | 0/120 | 75/120 |
| BBQ sauce | 0.4367 → 0.1555 | 1/8 | 10/120 | 0/120 | 53/120 |
| Butter | 2.0137 → 0.4088 | 0/8 | 3/120 | 0/120 | 78/120 |

The historical, unmodified A0 was strictly successful on 37/120 of the
same requests. Each new snapshot lost all 37. It also lost **all 38** of
A0's correct first grasps: the few new correct choices occurred on other
requests. Comparing rates alone hides that turnover. These are observations
about particular snapshots, not the isolated causal effect of coverage.

## Which object was requested in a given scene?

Rotate the role of each snapshot per request. This is a regrouping of the
same 360 validation runs, not another evaluation. The baseline is reused
from the [checked 030 projection](../codex-030-benchmark-execution/factor_projection.json).

| Role, each over the same 120 requests | First requested / partner / other / none | Transport | Strict | Other run ≥3 | Strict for 20 more / followed |
|---|---:|---:|---:|---:|---:|
| Unmodified reference | 38 / 39 / 15 / 28 | 38 | 37 | 73 | 37/37 |
| Requested target withheld | 7 / 11 / 28 / 74 | 6 | 0 | 84 | — (0 eligible) |
| Partner withheld | 10 / 7 / 11 / 92 | 2 | 0 | 60 | — (0 eligible) |
| Both supervised | 3 / 6 / 14 / 97 | 1 | 0 | 62 | — (0 eligible) |

* On the same image pair and snapshot, the withheld and supervised requests
  both got a correct first grasp in **0/120** directed comparisons. The seven
  correct withheld choices were all alphabet soup on swapped starts.
* On the **same request**, changing from target withheld to partner withheld
  lost five correct first grasps and gained eight, not simply three gains.
  These comparisons share only 30 distinct source starts and one training seed.
* Of the 360 adapted validation runs, 129 ever came within 10 cm of the target,
  73 touched it, and 20 reached a stable target grasp. None reached the
  inside-basket criterion even once. These are marginal event counts, not
  evidence of a single failure cause. A looser contact rule at the end did
  not rescue the score. Transport uses the original motion-event definition,
  not proximity to the receptacle.

## Verify locally

```sh
D=experiments/shared/codex-152-target-rotation
python "$D/exposure152.py"
python "$D/card152.py"
python -m unittest discover -s "$D"
```

All 384 fresh rollouts (360 validation plus 24 in-sample) had a separate
CPU replay checking the actions, state stream, events and terminal state.
The six pilot requests are counted once. There were 90,240 physics ticks
and 9,216 policy replans, excluding synthetic checks. Public verification
recounts the signed-off evidence; it does not resimulate the private action
arrays. No result alters the Core or Pace denominators. The binding excludes
neither exposure during pretraining nor differences between the adaptation
and original data distributions. Diagnose the train-to-control discrepancy
before using this contrast to investigate generalization.
