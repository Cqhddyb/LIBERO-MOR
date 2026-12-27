# Are there usable visual cues at hand-back?

[Registration](../2026-12-27-codex-128-rua-rgb-prototypes.md) · [Folds](plan.json) · [Integer distances](distances.json) · [Diagnostic card](card.json)

A constant action can look resistant to inaccurate command logs. But is
there enough information in the **images** to do better on the six selected
states? This positive control receives demonstrations, **not** the same
information as a zero-shot planner. It is not a model ranking or new rollout.

## Leave out the complete layout

Each [worker process](worker128.py) receives just one pair of front and wrist
RGB images and examples from the **other** layout. Each example has two images
and the actual historical request (`plate` or `basket`) from the earlier tool
trace, not a ground-truth landing supplied by the judge. In these six selected
states requests match the independently verified landings. No test-side log,
current goal, pose, object name, layout index, action history, filenames or
outcome is sent to the worker. Evaluation uses a fresh process and temporary
working directory for each input. This is data separation, not a security sandbox.

- Test layout 0: four queries, one example per class from layout 1.
- Test layout 1: two queries, two examples per class from layout 0.

Reduce each 256×256 RGB array to 16×16 tiles by summing the 16×16 pixels in
each tile separately per channel. With `n` examples per class, compute the
squared Euclidean distance between `n × query` and the sum of the class
examples. This is an integer-scaled nearest-centroid rule. Sum the two camera
distances for the main test. A tie is invalid. The rule, unweighted sum,
camera breakdown and label-swap control were fixed before running the worker.

## Results

| Practice labels | Cameras | Layout 0 | Layout 1 | Both locations right | Crossed groups | Also both orders |
|---|---|---:|---:|---:|---:|---:|
| Recorded requests | Both | 4/4 | 2/2 | 3/3 | 12/12 | 6/6 |
| Recorded requests | Front | 4/4 | 2/2 | 3/3 | 12/12 | 6/6 |
| Recorded requests | Wrist | 4/4 | 2/2 | 3/3 | 12/12 | 6/6 |
| Reversed labels | Each of the three settings | 0/4 | 0/2 | 0/3 | 0/12 | 0/6 |

There were no ties. Swapping labels reverses the two distances by construction;
it checks mapping and scoring, not an independent finding. Given a predicted
receiver, a fixed rule chooses open exactly when it matches the requested one.
We project these predictions onto the [126 history questions](../codex-126-rua-command-history/README.md)
and [127 crossed checks](../codex-127-rua-handback-suite/README.md). This is
**six visual queries**, not 72 new decisions for each camera or 136 scores
for a complete selector. The crossing requires both images and both displayed
commands to be right; the last column also reverses the button mapping.

The results demonstrate accessible image differences, not semantic object
recognition. Arm pose, background, height or view-specific cues could suffice.
Both folds use the same table and the same two kinds of receiver. Each fold's
test images become examples in the other fold. Do not treat projections as
independent samples, compare to a planner without examples as if permissions
were identical, or infer a training or architectural cause.

## Recount or reproduce

```sh
D=experiments/shared/codex-128-rua-rgb-prototypes
python "$D/card128.py"
python -m unittest discover -s "$D"
```

The recount checks the published distances, reversed labels, folds and action
projections, not the private images. To compute new distances, use a separate
registered output directory and the [rebuilt handovers](../codex-122-rua-rebuild-interface/README.md).
Use Python 3.10 with NumPy 1.24.3 available in isolated mode:

```sh
python "$D/prepare128.py" --packets "$OUT/packets" --out "$OUT/other-layout" \
  --plan-sha 7e521c6db912864efaf6092fd81527173216f7c60825be86f92f9410ed221e35
```

Compare each `result.json` against [the published distance records](distances.json)
by request digest. Do not overwrite the frozen evidence or send raw images to a
public repository.
