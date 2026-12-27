# Living-room stereo skill check

A forced tool control is **not** an autonomous score. The original wrist-only package
filter had no complete outputs on these five layouts ([129](../codex-129-rua-living-skills/gate.json)).
The two-view rule was developed with layout 0 only. Keep that split separate:

| Split | Tool available | Completed / registered | Strict / strict20 / tolerant | Paired destinations distinguished | Independent CPU replays |
|---|---:|---:|---:|---:|---:|
| Development | 1/1 | 4/4 | 4 / 4 / 4 | 2/2 | 4 |
| Transfer | 4/4 | 16/16 | 16 / 16 / 16 | 8/8 | 16 |

These are four transfer **layouts of one object graph**, not sixteen independent scenes.
The new tool changes multiple filters. Neither an isolated effect of sensor choice nor
an increase in agent SR is identified: there was no previous executable denominator.

From this directory, with Python 3.10+ and NumPy (OpenCV for fusion tests):

```sh
python ../codex-129-rua-living-skills/gate129.py --verify ../codex-129-rua-living-skills/gate.json
python skills130.py --verify dev
python skills130.py --verify transfer
python test_skills130.py
```

This verifies compact receipts, not a fresh physics or model run. For fresh reproduction
use the pinned 031 Linux MuJoCo stack, assets from 110 and software EGL (see
[the sensor requirements](../../../scripts/vla_diag_atlas_rgbd.py)). Use separate fresh
roots, a hidden CUDA device list, and `LIBGL_ALWAYS_SOFTWARE=1`, `GALLIUM_DRIVER=llvmpipe`,
`MUJOCO_GL=egl`, `PYOPENGL_PLATFORM=egl` and only the Mesa vendor manifest:

```sh
python ../codex-129-rua-living-skills/gate129.py --run "$VIEWS"
python skills130.py --run "$DEV" --split dev --source "$VIEWS"
python skills130.py --run "$TRANSFER" --split transfer --source "$VIEWS"
```

A different RGB or calibration hash fails closed. Control wall time excludes one-time
visual localization, reset and replay. The autonomous policy is tested separately.
