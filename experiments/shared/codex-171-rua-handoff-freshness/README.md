# Did the agent see what happened during the skill?

[Registration](../2026-12-28-codex-171-rua-handoff-freshness.md) · [Sensor contract](../../../scripts/vla_diag_rua_freshness.py) · [Frozen questions](roster.json) · [Episodes behind the choices](../codex-135-rua-physical-action-tree/README.md) · [Decision card](card.json)

A same-tick cache can [save time](../codex-150-rua-live-budget/README.md).
Keeping the last frame **across** an action can hide that action's result.
This test changes observation age, not computational cost. At physical tick
240 the worker is asked whether to reopen the fingers in place (`RETRY`, a
bounded direct override) or delegate a lift without changing them (`RETRACT`).
In one branch the release worked. In the other, the gripper was forced to
stay closed at ticks 221–240. The controller has 40 ticks left in either case.

Each pair has identical commands and states through tick 220. Supply either
the current or tick-220 front/wrist images, independently of whether the
gripper opening comes from tick 240 or 220. Keep the rest of the question
unchanged, including the original instruction and latest tool requests. Do
not tell the planner about the fault. The score requires retracting when
empty **and** reopening when still holding. The strict and tolerant scores
are separate lookups on the chosen, previously executed branches. A second
opening attempt on an empty grasp need not cause physical failure.

## Matched results

**The 8B planner selected branches with exactly the same 25/32 strict
outcomes when the gripper reading was stale, yet it lost all nine correct
paired responses.** The images remained current. With the old reading,
it reopened ten times on already empty grasps, versus zero with the current
reading. None of those extra openings affected the terminal verdict. This
is a difference in action selection, not evidence of damage or a speed cost.

The transfer panel has 16 pairs on four related layouts of one living-room
object graph. Each side has 16 opportunities. `Both` requires both actions
to be appropriate in the **same** pair. The last two columns are outcomes of
the chosen existing branches. Tolerant counts matched strict throughout,
and every model reply was legal.

| Qwen3-VL-Instruct | Old inputs | Retry when empty | Retry when held | Both | Strict normal | Strict blocked |
|---|---|---:|---:|---:|---:|---:|
| 2B | Neither | 4/16 | 0/16 | 0/16 | 16/16 | 0/16 |
| 2B | Both cameras | 1/16 | 0/16 | 0/16 | 16/16 | 0/16 |
| 2B | Opening | 0/16 | 0/16 | 0/16 | 16/16 | 0/16 |
| 2B | Cameras and opening | 0/16 | 0/16 | 0/16 | 16/16 | 0/16 |
| 8B | Neither | 0/16 | 9/16 | 9/16 | 16/16 | 9/16 |
| 8B | Both cameras | 1/16 | 11/16 | 10/16 | 16/16 | 11/16 |
| 8B | Opening | 10/16 | 9/16 | 0/16 | 16/16 | 9/16 |
| 8B | Cameras and opening | 11/16 | 11/16 | 0/16 | 16/16 | 11/16 |

With a current opening, replacing just the images changed 3/32 answers for
each worker. The 8B worker gained two correct pairs and lost one, while
2B gained and lost none. This does not show that old images help in general.
With current images, replacing just the opening changed 4/16 of the changed
packets for 2B and 10/16 for 8B. On the separate development layout, the
paired counts in table order were 0, 0, 0, 0 for 2B and 1, 2, 0, 0 for 8B,
out of four each.

Both frozen workers used CPU BF16, greedy decoding and a 32-token limit,
with 23,580 input tokens per model across the 60 new packets. The [pilot](pilot.json)
and [remaining receipts](rest.json.gz) cover exactly these new packets.
These decisions do not compare model architecture, hardware speed or
whether a robot can autonomously reach these states.

## What the worker could actually distinguish

- **Both channels old:** the two sides have the same visible packet. No
  deterministic stateless worker can get both choices right. This is an
  information limit, not evidence about a planner's capabilities.
- **Only the opening old:** all 20 blocked grasps had different raw readings
  at 220 and 240, but all were identical after formatting to three decimals.
  Only the normal side receives different text. Decisions on the unchanged
  packets are reused, not independent observations.
- **Only the images old:** both branches see the same pre-release image pair,
  but the current opening differs. This isolates whether changed images can
  change answers given that value. It does not measure camera speed.

The aperture-only [example worker](../codex-167-rua-process-card/example167.py)
illustrates why a task success rate is insufficient. It passes 16/16 paired
transfer checks with current opening and 0/16 with the old opening, regardless
of the images. Its selected physical branches still pass strict on **both**
sides of **every** transfer pair in all four conditions. This is a control,
not a learned agent. One external process answered all 100 distinct inputs;
the image-backed verification and no-image self-check produced identical cards.

## Check a live adapter before measuring its policy

Stamp bytes at the trusted sensor boundary after applying the permitted
transform and **before** cache insertion. Keep each stamp with its bytes.
Use the simulator's confirmed tick, not an agent's timestamp. Encode each
camera and proprioceptive field separately. On a normal run the default
`planned_age=0` rejects an old reading. Only the test host may authorize a
specific nonzero age in a registered intervention. Do not retag the cached
frame as current or let a worker choose the age.

```python
from scripts.vla_diag_rua_freshness import Stamp, deliver

# Example payload; use the actual reading and a unique episode in the adapter.
opening = b'0.582'
stamp = Stamp.capture('example', 'agent-rgb-v1', 'opening', 220, opening)
expected = dict(episode='example', profile='agent-rgb-v1', sensor='opening', tick=240)
# deliver(stamp, opening, **expected) would raise ValueError.
assert deliver(stamp, opening, **expected, planned_age=20) == opening
```

The profile must include permissions and observation transformations. The
check compares metadata and bytes; it cannot detect a sensor that gives a
false acquisition timestamp. A freshness error is an evaluator fault, not a
failed model choice. Keep capture cost and observation age on separate axes.

## Recount and connect an external worker

From the repository root with Python 3.10+, NumPy and Pillow, no simulation
or checkpoint needed for these commands:

```sh
D=experiments/shared/codex-171-rua-handoff-freshness
CLI=scripts/vla_diag_rua_sensor_age.py
python "$D/card171.py"
python "$CLI" self-check
python -m unittest discover -s "$D"
```

For an independent replication first complete the [Linux CPU build](../codex-139-rua-clean-rebuild/README.md).
Keep its environment, `$WORK/bank` and `$WORK/tree40.zip`. For the early
views use a new private directory. Never retry a pending step. Stop if the
pilot digest differs; do not fill missing entries from the publication.

```sh
set -eu
VIEWS="$WORK/old-views"
PIN=54da563bff035ab459176760ebf54c42f8f048d6933785d959553982ce9e3056
python "$D/capture171.py" "$VIEWS" --bank "$WORK/bank" --group 0
# Only if the final digest printed above equals PIN:
for g in $(seq 1 19); do
  python "$D/capture171.py" "$VIEWS" --bank "$WORK/bank" --group "$g" --pilot "$PIN"
done
python "$D/card171.py" --images "$WORK/tree40.zip" "$VIEWS"
```

Both the run and verify steps check the image bytes. Replace the example
with a trusted **stateless, deterministic** JSONL worker. Each input contains
only `text` and a base64 `rgb` pair, front then wrist, 256×256×3 bytes each.
Return the question digest and one of `RETRACT` or `RETRY`. Invalid answers
stay in the scheduled decision count with no branch outcome. Never provide
access to the simulator, labels or earlier decisions. Local process isolation
is not a security sandbox.

```sh
EXAMPLE=experiments/shared/codex-167-rua-process-card/example167.py
RUN="$WORK/freshness-example"
python "$CLI" run "$WORK/tree40.zip" "$VIEWS" "$RUN" --worker python -I -u "$EXAMPLE"
python "$CLI" verify "$WORK/tree40.zip" "$VIEWS" "$RUN"
python "$CLI" score "$RUN/answers.json" "$WORK/recount.json"
```

`score` checks the transcript against the roster, not who produced it.
Verify an existing session instead of running it again. New workers answer
100 different packets, not 160. The published model jobs reuse the 40
[original answers](../codex-138-rua-missing-aperture/README.md) and add 60
new decisions each, including three pilot questions. The 20 CPU replays
stopped at tick 240. Each reproduced the shared 220-tick history and the
normal hand-back through tick 240, including both image digests and the
opening. No new task completion, real-time trial or autonomous route is claimed.
