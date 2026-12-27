# Is there a repeatable visual cue for which package is held?

[Registration](../2026-12-28-codex-169-rua-object-prototypes.md) · [Fixed packets](plan.json) · [Pilot](pilot.json) · [Remaining distances](rest.json) · [Card](card.json)

**Yes, on these two workspaces, given four labelled examples.** A simple
image comparison distinguished the held packages on every matched pair
using both cameras or the wrist alone. The same rule using only the front
camera missed at least one package in six of eight living-room pairs.
This is a check that useful differences are present in the inputs, not a
third agent or a fair ranking against workers without examples.

## Protocol

Use all four living-room development grasps: two packages × two receivers.
The two class codes come from the prior **pickup commands**, checked against
the physically held object in these examples. Never use a test-side command.
Every isolated process receives four class bytes, four paired RGB examples
and one new front/wrist image pair. No filenames, poses, instructions,
opening, target labels, other calls or local task metadata are supplied.
There are 16 living transfer queries, six main-table queries and one uniform
gray query. Every input is distinct from the practice set.

The [worker](worker169.py) uses the [earlier receiver control's](../codex-128-rua-rgb-prototypes/README.md)
fixed 16 × 16 grid of tiles. Sum each color channel in each tile. Compute
squared distance from the query to each class mean, multiplying by four to
keep the arithmetic integral. Sum both cameras for the primary comparison.
A tie is invalid. Camera-specific numbers come from the same computations,
not extra requests. An independent implementation groups pixels by strides
and checks every integer distance.

## Results

`Both objects` requires two correct predictions for opposite packages at the
same layout and receiver. Two main-table states have no such counterpart.
They contribute only to single-image counts. The table does not combine
the workspaces or treat the two cameras as independent trials.

| Input | Living transfer | Both objects | Main | Both objects |
|---|---:|---:|---:|---:|
| Both cameras, primary | 16/16 | 8/8 | 6/6 | 2/2 |
| Front alone | 10/16 | 2/8 | 4/6 | 1/2 |
| Wrist alone | 16/16 | 8/8 | 6/6 | 2/2 |
| Both, example labels reversed | 0/16 | 0/8 | 0/6 | 0/2 |

No ties. The gray control consistently predicted cream cheese and failed
every paired comparison. Swapping the practice labels reverses distances
by construction; it checks the mapping, not a separate scientific effect.

To project onto the [held-object probe](../codex-168-rua-held-object/README.md),
use the predicted identity to select each name in either option order, then
open only if this identity matches the user request. The host supplies this
rule, **not** a language model. The projection passes all 12 questions per
pair exactly when both predictions are correct. These derived choices do
not count as additional inference or physical episodes.

Pose, packaging color, scale or background correlations could be enough.
Neither camera is shown to be necessary for all methods. The examples cover
both identities, so this is not novel-object recognition. In particular,
these controls cannot identify a planner's training exposure or establish
an architectural limitation.

## Recount or reproduce

Python 3.10+, NumPy and Pillow, from the repository root:

```sh
D=experiments/shared/codex-169-rua-object-prototypes
python "$D/card169.py"
python -m unittest discover -s "$D"
```

For raw-pixel verification, follow the [two builders](../codex-168-rua-held-object/README.md#verify-and-connect-a-new-worker)
to set `ZIP` and `PACKETS`. This command rechecks **all** distances without
issuing worker requests:

```sh
python "$D/card169.py" --images "$ZIP" "$PACKETS"
```

For a new registered replication, use NumPy available to `python -I` and an
unused private `RUN` directory. Do not rerun an existing session. Check the
first two receipts before the remaining 21. Stop on any mismatch:

```sh
PIN=79053eb12b0d1c95b6c4f7b6e297c4c3feadd8a2a3599190ab94c7032bb7c98b
PILOT=3d51c9fe8de0b1184a1b0b0e274dde664ee02524399c1343784c4212125d259a
python "$D/probe169.py" "$ZIP" "$PACKETS" --out "$RUN" --roster "$PIN"
# Only if the printed pilot digest matches PILOT:
python "$D/probe169.py" "$ZIP" "$PACKETS" --out "$RUN" --roster "$PIN" --pilot-pin "$PILOT"
```

The final digest should equal `243efac747eeee0dc4876d471fad748e02973ea67ed98c3e67ded983578d5ecb`.
These checks assume compatible rendering and trusted local code, not a
security sandbox or cross-renderer validation.
