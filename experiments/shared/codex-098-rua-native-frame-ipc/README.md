# Codex 098 · Real LIBERO frames through RUA `api.read`

Scope frozen before capture: `libero_spatial-01-i16-clean` from 096 (first
eligible Spatial task), same BDDL, task/init and ten settling ticks. Capture
only the initial 256×256 external and wrist RGB, with no policy call, action
rollout, label or model score. Require the settled-state digest to match. Log
whether each camera matches 096; do not re-render repeatedly to find a match.
No claims about the private RoboRSIBench backend. Aim: use a real sensor
payload to test our process boundary (atomic keys, immutable ref, decoded and
encoded views; identical source across clean and central RGB masking). A
synthetic child checks delivery. No real agent or SAM/GraspNet service.
