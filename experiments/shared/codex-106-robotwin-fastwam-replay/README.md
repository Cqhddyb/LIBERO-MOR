# FastWAM: does a real CPU rollout reproduce the archived lift?

**Yes, on the recorded projection of one existing trajectory.** This is not a
second policy sample. [Registration](../2026-12-27-codex-106-robotwin-fastwam-replay.md)
| [052 trace and thresholds](../codex-052-robotwin-fastwam-independent-check/README.md)
| [Archive analysis](archive.json) | [Fresh simulation receipt](receipt.json).

We built the original demo_clean scene at the only predeclared nominal seed
(100000, pot model 0). No archived pose or success bit was used to drive it.
With the native qpos controller, dual TOPP paths and 250 Hz PhysX CPU steps,
111 commands generated 8,038 checks. Reissuing the last command 20 times
added 20 single-step checks. Each step matched pot pose, both TCP positions,
both pot contact landmarks and scene contact count exactly under canonical
JSON. All 131 command boundaries matched. Weak, relaxed and strict geometry
first held at checks 4,450, 7,817 and 8,038. The last 20 passed all three.
These are lift-specific geometry predicates, **not** a contact-free release.

## Verify

```sh
D=experiments/shared/codex-106-robotwin-fastwam-replay
python "$D/archive106.py"
python -m unittest discover -s "$D" -v
```

This checks the original trace and compares recomputed hashes to the CPU
receipt; it does not re-run PhysX. To repeat the simulator run, use a fresh
writable directory outside the pinned RoboTwin root. Stage `cpu106.py`,
`archive106.py` and `replay106.py` there, make that directory and the original
`.deps` available on PYTHONPATH, provide the trace at the relative location
in `replay106.py` and the versions and source files in `cpu106.py`. Run in a
fresh Python 3.11 process with no display or GPU:

```sh
unset DISPLAY
export CUDA_VISIBLE_DEVICES='' VK_DRIVER_FILES=/dev/null VK_ICD_FILENAMES=/dev/null
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
python -B -P -u replay106.py /path/to/pinned/RoboTwin
```

Exit 2 records the first mismatch. Do not search for a passing seed. The
original effective seed and full initial state were not saved. No claim of
full state equivalence, re-rendered images or identical model responses.
The [admission contract](../codex-043-robotwin-vla-diag-adapter/README.md)
also requires perturbation replay and a canonical process episode. We do not
change any official gate or leaderboard here.
