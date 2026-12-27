# One missed observation during approach

[Registration](../2026-12-27-codex-105-atlas-tbd-missed-observation.md) | [Plan](plan.json) | [Paired card](card.json) | [Development](development.json.gz) | [Other starts](other_starts.json.gz)

At the tick-49 replan only, hold the external RGB, wrist RGB or one end-effector
coordinate (Y) at its tick-37 value. The missed update adds 0.6 s of age at
20 Hz. The following request gets a fresh reading. No physical fault, pose
edit or language change is applied. The same [20 historical controls](../codex-103-atlas-tbd-actuation-world/controls.json.gz)
are reused in all three comparisons, with no additional clean inference.

All 60 TBD-VLA episodes were eligible. Each matched the first 48 actions and
states of the control. The three branches had identical pre-injection requests
at both ticks. The zero-strength packet equalled the original packet in every
trial. All 60 passed independent no-render action replay. This is a single
Atlas tabletop with five related starts and four task instructions, **not**
an independent sample of 60 tasks or evidence of cross-scene generalisation.

| Event | Clean | External RGB | Wrist RGB | EEF Y |
|---|---:|---:|---:|---:|
| First affected 12-action chunk differs | - | 20/20 | 20/20 | 18/20 |
| Stable target grasp | 10/20 | 10/20 | 10/20 | 10/20 |
| Ever strict | 6/20 | 7/20 | 7/20 | 5/20 |
| Strict20 / followed | 6/6 | 7/7 | 6/7 | 5/5 |
| Lost by end / ever strict | 3/6 | 4/7 | 2/7 | 3/5 |
| Terminal strict | 3/20 | 3/20 | 5/20 | 2/20 |
| Strict lost / gained vs clean (counts) | - | 1 / 1 | 1 / 3 | 1 / 0 |
| Tolerant | 4/20 | 6/20 | 6/20 | 4/20 |
| First pass | 2/20 | 1/20 | 1/20 | 1/20 |
| Extra closure | 13/20 | 15/20 | 15/20 | 15/20 |
| Regrasp | 5/20 | 3/20 | 4/20 | 4/20 |
| Other-object contact run >=3 | 13/20 | 13/20 | 13/20 | 14/20 |

All three loss counts refer to **the same clean success**: start 0, `ar`.
The package reached the intended basket and was released, but the fingers
touched the basket during 1, 10 and 9 of the last ten ticks respectively.
All three qualified as tolerant. The basket is the receiver, not a bystander.
External RGB left aggregate strict unchanged because a different cell (start
2, `ap`) gained a success. This also happened under wrist lag.

Median image differences were 6,336 external and 64,934 wrist pixels out
of 65,536; median Y error was 3.10 mm. Matching the duration does not match
the severity. Two genuine Y changes produced no command difference. None of
these counts alone measures sensor importance or identifies a training or
architecture cause. A low baseline leaves few existing successes to lose.

The 16,800 control ticks and 1,440 requests took 654.844 s of summed control
wall time, including 365.053 s of synchronous waiting (wrapping and transport
included), versus 840 s simulated. These lockstep clocks are not throughput
of parallel shards or a real-time deployment score.

```sh
D=experiments/shared/codex-105-atlas-tbd-missed-observation
python "$D/sensor_card.py" --dev
python "$D/sensor_card.py"
python -m unittest discover -s "$D" -q
```

Python 3.10+ and NumPy. Offline recount checks command, state and channel
digests, scalar differences, intervention timing, eligibility, clocks and
paired outcomes. It does not rerender images, remeasure pixel counts from
private RGB or run the model. For a fresh authorised reproduction use
`run_sensor.py` with a separate new `--run` directory, the original simulator
and worker stack, `--part development --shard 0` and `--shard 1`, then the
two `other_starts` shards. The second group checks every development receipt.
An existing attempt is never overwritten.
