# Quantitative drawer opening: excluded pilot / 定量留缝先导未准入

**No benchmark rows added.** The control is privileged, not a policy. Both starts failed qualification. Do not run the actuator again. The remaining six starts were not released. [Registration and closure](../2027-01-01-codex-434-atlas-drawer-aperture.md).

| 工作面 main | 指令 (mm) | 首次进入目标 (拍) | 过程最小开度 (mm) | 最终开度 (mm) | 机器人触柜身 (拍) |
|---|---:|---:|---:|---:|---:|
| 木柜 | 50 | 142 | 18.957 | 65.616 | 30 |
| 木柜 | 100 | 106 | 51.656 | 115.979 | 0 |
| 木柜 | 不动 | — | 141.265 | 141.265 | 0 |
| 白柜 | 50 | 146 | 18.798 | 65.476 | 29 |
| 白柜 | 100 | 113 | 51.589 | 115.931 | 0 |
| 白柜 | 不动 | — | 151.743 | 151.743 | 0 |

Each push passed through **both** bands (50±12, 100±12 mm), then left them. None reached 20 consecutive in-band ticks without contact. The native goal only checked that the two unrequested drawers stayed closed; it was true on all 1,680 ticks, including both idle controls. A transient hit or that goal would not identify which instruction was executed. No inference about the cause of the displacement is needed for exclusion.

From the repository root, Python 3.10+, standard library, offline only:

```sh
python -B -I -S experiments/shared/codex-434-atlas-drawer-aperture/aperture434.py --verify pilot
python -B -I -S experiments/shared/codex-434-atlas-drawer-aperture/audit434.py
```

The second reader imports neither the original scorer nor the simulator. It reconstructs both targets on each of six traces (12 judgments), checks the pinned evidence, release, handovers and replay commitments, and must reproduce the full report hash. It cannot recover private actions or re-execute physics. The gzipped traces contain joint positions in µm, bystander distance in µm and angle in millidegrees, contact bits (top 1, middle 2, bottom 4, case 8, bystander 16), original support and native guard.
