# Codex 097 · ASPIRE: intercept shared observations before tool composition

**Question.** Can an RUA issue a segmentation call and see the original camera
even though its explicit camera request was masked? **Yes** when a generic
proxy wraps an already constructed `CapApi`. `segment_text` reads via its own
`self.get_observation()`, not via the outer proxy. This is an integration bug
in our wrapper placement, not a weakness or a score of ASPIRE.

## Reproduce offline

Use a clean [NVlabs ASPIRE](https://github.com/NVlabs/ASPIRE) checkout at
`fa00f0ef2bc1d91d594b9aa502c22133c9f538f7` (Python + NumPy):

```bash
python experiments/shared/codex-097-rua-aspire-cap-boundary/cap_boundary.py --upstream /path/to/ASPIRE
```

This runs the upstream `CapApi` and validated public dataclasses, not a
reimplementation. Sensors, simulator, trajectory executor and segmentation
provider are deliberately synthetic. No gateway calls, SAM3, real worker,
robot actions or physical scores. The command compares the observed report
with `boundary.json`. The negative control deliberately reconstructs the old
outer proxy; the production `wrap_api` now refuses this placement.

**Fix.** Wrap the host `EnvironmentAdapter` before creating `CapApi` (083).
Check direct reads, the actual camera delivered to a segmentation provider,
`step().observation` and trajectory `final_observation`. The 8×8 fixture must
mask exactly the central 4×4 pixels, preserving depth, intrinsics and the
original input. Check state dropout on direct and nested reads, instruction
substitution on both paths and command noise without changing the gripper.
The per-command hook refuses to apply action faults to a whole trajectory.
Counts are events, not independent trials. All five inputs pass through the
083 → 090 → 091 chain without entering a scoring denominator. In particular
`condition_hidden_from_policy` is the actual 083 field, and a Transfer
Playground cannot become Exam by protocol name alone. Skill mentions, explicit
reuse declarations and verified execution are distinct; the last stays unknown.

## Live boundary

The [RoboRSIBench integration](https://scalelab-evolve.github.io/docs/zh/docs/roborsibench/policy-library/aspire/)
uses a [separate submodule](https://scalelab-evolve.github.io/docs/zh/docs/roboevolve/dependencies/).
RoboEvolve `5955682` points to `plugin/RoboRSIBench` at
`1feec5938202779c61056ae4b218a8b5d1ae3679`. The configured remote returned
`Repository not found` here. This does not distinguish access restrictions
from an unavailable/moved repository.
The public upstream checkout is not the plugin. Inspect how its worker
constructs and exposes tools before repeating this test on the real boundary,
including any separate camera or service paths. Do not expose host state to
worker code. Require matching gateway budget and service versions, one frozen
skill artifact shared across clean/occlusion and both exam seeds, verified
plan/seed mapping, and independent physical check + replay. The proposed
Transfer / supermarket / B1 × two seeds × two conditions is a wiring pilot,
not a transfer-effect estimate. Compare against matched Zero-shot and Direct
on common Exam targets before interpreting transfer; do not import official
scores, assume caching equals skill execution, or pool with native VLA SR.
