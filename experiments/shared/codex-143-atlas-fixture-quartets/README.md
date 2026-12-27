# Can we compare the same two actions alone and in either order?

[Registration](../2026-12-27-codex-143-atlas-fixture-quartets.md) · [Frozen requests](plan.json) · [Pilot](pilot.json) · [Admission](admission.json)

Each quartet requests the drawer operation, the stove switch, the drawer
then the stove, and the stove then the drawer. The two sequences have **the
same terminal predicates**. To credit a sequence the evaluator must observe
the order from the joint trace, not from a simulator success bit. A single
request changes the terminal predicate as well as the words. Neither the
resulting predicate list nor the scene and reset metadata go to a policy.

## Measured gate: the visible subset is directionally biased

All 48 CPU resets agreed within their respective groups. No requested action
was passively triggered over 12 × 560 ticks. All 48 EGL comparisons matched
the expected CPU resets and both views were the same within each quartet.
But only **5/12** groups (20/48 requests) passed the visibility criterion.

| Target drawer | Groups | Target visible | Knob visible | Admitted groups |
|---|---:|---:|---:|---|
| Open a closed drawer | 6 | 0 | 6 | None |
| Close an open drawer | 6 | 5 | 6 | 1, 2, 6, 9, 10 |

The one invisible open drawer is the bottom drawer in group 5. The five
positive drawer pixel counts range from 42 to 2,186. Every knob had at least
488 pixels. A comparison of opening versus closing is **not estimable** here.
An absent target in the initial external segmentation does not establish what
a moving wrist could see. These are zero policy calls, not zero policy SR.

See the [paired inward-facing geometry test](../codex-144-atlas-inward-fixtures/README.md)
for a separate design that changes yaw on all 12 groups. It is not a repair
or replacement of these receipts.

## Why four physical resets?

The [original census](../codex-031-atlas/README.md) measured one request per
start on its historical stack. Selecting one candidate per graph from that
census is not evidence that the two singles and both orderings will have
identical inputs on another stack. The deterministic matching uses each of
six drawer actions paired with each stove switch exactly once. It never uses
camera pixels, policy results or outcomes of this admission run to reselect a
start. There are three workspaces, two cabinets and two bystanders, not 12
new rooms. Layouts, render passes and physical checks are not new tasks.

1. For each request reparse the generated BDDL and settle for 30 open-gripper
   ticks at 20 Hz. Check all four joint predicates against the simulator from
   reset through handover. Check stability, the fixture configuration and the
   whole reset trajectory across requests. A drawer in the dead band is
   **neither** closed nor open. A failed initial predicate is not a policy loss.
2. From the first reset, also hold still for 560 control ticks. The `truth`
   string encodes the two requested actions as bits 1 (drawer) and 2 (stove).
   Any three consecutive true samples for either action reject that quartet.
3. For CPU-qualified groups reconstruct all four on one EGL device. Compare
   each reset to its CPU record, and compare both 256² camera hashes and
   external segmentation counts across requests. The four counts are upper,
   middle and lower moving drawers and the moving knob. Fixed bases do not
   count. Any completely invisible requested component rejects **all four**
   requests. A single visible pixel passes this minimal screen; it does not
   establish visible handles, depth, reachability or solvability.

## Recount without a GPU

Run from the repository root with Python 3.10+ and NumPy:

```sh
D=experiments/shared/codex-143-atlas-fixture-quartets
python "$D/gate143.py" --verify "$D/admission.json"
python -m unittest discover -s "$D"
```

For a fresh physical gate use the LIBERO simulator stack in the [reset
receipt](../codex-031-atlas/reset.json), the [base assets](../codex-110-atlas-four-workspaces/assets.json)
and [26 fixture dependencies](fixtures.json) under `libero/libero/assets`.
Use Linux with an idle NVIDIA EGL device, the repository on `PYTHONPATH`,
and no other process controlling that device. Example (set `GPU` to the
physical index). Each step requires a new stage directory; do not overwrite
partial measurements or merge handovers from different stacks.

```sh
set -eu
D=experiments/shared/codex-143-atlas-fixture-quartets
G="$D/gate143.py"
R=$(mktemp -d)
export PYTHONPATH="$PWD${PYTHONPATH:+:$PYTHONPATH}"
export CUDA_VISIBLE_DEVICES='' PYOPENGL_PLATFORM=egl MUJOCO_GL=egl
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
python "$G" --run "$R" --phase pilot
python "$G" --run "$R" --phase pilot --gpu "${GPU:?select an idle device}"
python "$G" --verify "$R/pilot.json" --phase pilot
```

Inspect the pilot even if it is excluded. For an exact reproduction, verify
its canonical digest before proceeding in the same shell:

```sh
PIN=72d835a782ce132c672dee55447d2d321b79151ae0bb2b75d95713326ea2154c
python "$G" --run "$R" --pin "$PIN"
python "$G" --run "$R" --pin "$PIN" --gpu "$GPU"
python "$G" --verify "$R/admission.json"
python -c 'import json,sys; assert json.load(open(sys.argv[1]))==json.load(open(sys.argv[2]))' "$D/admission.json" "$R/admission.json"
```

A renderer or numeric mismatch invalidates substitution, not the model.
Neither these receipts nor any of the neutral controls are policy scores.
