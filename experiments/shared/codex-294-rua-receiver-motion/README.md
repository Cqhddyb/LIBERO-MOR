# A placement can pass when the gripper carries the container

[Registration](../2026-12-30-codex-294-rua-receiver-motion.md) · [Why the two checks differ](../2026-12-30-codex-293-rua-split-repair.md) · [Try your evaluator / 自有日志接入](portable.md) · [Development archive digest](dev_archive_v2.json)

## Transfer: did the counterexample inflate the repair result?

**No. All 113 strict recoveries on the transfer panel had a confirmed target transport.** The gripper did carry the original container together with the object without a confirmed grip on the object in three other attempts. None of those three passed strict. Report these events separately from the three development examples below, where all three did pass.

| Confirmed misdelivery, by original container | Paired starts and first assignments | Target-carry witnessed finishes | Container carried with target, no confirmed target grip | Of these, final strict |
|---|---:|---:|---:|---:|
| Tray | 146 | 91 | 0 | 0 |
| Basket | 145 | 22 | 3 | 0 |
| Total | 291 | 113 | 3 | 0 |

Each of 146 starts had two initial assignments, each with a matched wait and a regrasp branch. One of 292 assignments was unconfirmed, not another misdelivery. In the 291 confirmed cases the original container moved at least 10 mm in 19 attempts, versus none in the wait branch. Only three met the much stricter co-transport test. The gripper independently carried the target in 116 attempts, but only 113 finished with the required support and no conflicting predicate. Movement, grasp and task completion are distinct events.

These [584 instrumented replays](rest.json.gz) reuse [the earlier physical branches](../codex-293-rua-split-repair/README.md). No new agent actions were generated. [Full counts](card.json) · [Combined kit digest](archive.json). The transfer panel is not a random sample of real deployments.

```sh
D=experiments/shared/codex-294-rua-receiver-motion
python -B -I -S "$D/receiver.py" verify --transfer
python -B -I -S "$D/bundle294.py" RUA-Receiver-Motion-294.zip --transfer
# In the extracted archive: python -B -I -S receiver.py verify --transfer
```

## Development: what actually moved?

Of eight physical hand-backs, seven had a stable first placement in the wrong container for the opposite user instruction. One was unresolved. In each case we kept the remaining budget at 560 control ticks and redirected the second object. During the first 280 of these ticks we either waited with the gripper open or attempted to move the first object again. We observed both bodies in each replay, without generating new actions.

| Original container, confirmed misdeliveries | Attempts | Final strict | Exclusive support plus transports | Carried target | Carried original container with target, no confirmed target grasp |
|---|---:|---:|---:|---:|---:|
| Tray | 4 | 3 | 3 | 3 | 0 |
| Basket | 3 | 3 | 0 | 0 | 3 |

In the three basket cases, the basket rose **151–178 mm** and ended **374–408 mm** horizontally from its hand-back position. During the recovery window the gripper held the basket, the object was inside and touching it, and both bodies rose ≥30 mm and travelled ≥100 mm horizontally on the same sample. There was no three-sample bilateral grasp of the object. No such case occurred in the matched wait arm. **Two**, not all three, had a competing predicate during the final ten ticks. Checking only whether both bins fired would miss one case. The [independent detector](audit294.py) rechecks each event sample, not just the totals.

This is a finding about a **fixed privileged controller with one object combination**. A passing predicate is not an error in the implementation of that predicate. Moving the container is relevant when the requested operation is to pick and deliver the object. Do not apply the extra transport test to tasks where carrying the container is allowed. The original strict score is unchanged. These are 16 instrumented replays from the [32 development branches](../codex-293-rua-split-repair/pilot.json.gz), not additional trials or an agent success rate.

### Why a conflicting predicate is not a complete detector

![Gripper transports from the same kitchen start, using opposite corrections](development.png)

The [event timeline](case294.py) shows both directions at development slot 1. Both finish without an opposite-bin predicate. In the second case the bowl satisfies the tray predicate but is not in direct contact with the tray during the last ten ticks. The basket's displacement was 373.5 mm. The plotted intervals are individual samples above the motion and contact thresholds, **not** estimated motion paths. These are deliberately chosen counterexamples, not a frequency estimate. Rebuild the illustration with Pillow using `python -B case294.py new.png` in this directory.

## Reproduce or measure a new host

```sh
D=experiments/shared/codex-294-rua-receiver-motion
python -B -I -S "$D/receiver.py" verify
python -B -I -S "$D/bundle294.py" RUA-Receiver-Motion-294-Dev-v2.zip
```

No GPU, simulator or third-party dependencies. The archive is self-contained. After extraction use `python -B -I -S receiver.py example` and `measure` as in the [guide](portable.md). Report target transport, container transport, co-transport and final task success separately. Public files contain threshold events and summaries, not raw poses. The host is responsible for its contact and pose measurements; verifying a public digest does not re-run the private physics.
