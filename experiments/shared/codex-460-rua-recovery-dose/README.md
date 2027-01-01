# When should an agent take control back?

[Protocol and dated results](../2027-01-01-codex-460-rua-recovery-dose.md) · [fixed design](plan.json)

Recompute the fixed branches from the repository root, offline, with standard Python:

```sh
python -B -I -S experiments/shared/codex-460-rua-recovery-dose/dose460.py artifacts/atlas-instruction-pairs-402.zip both
```

The unit is an **instruction**, paired across conditions and controls. Two opposite instructions share each of eight starting states. These are known development cases, not independent tasks. Each run has 280 ticks, 20 Hz simulated time, a single 120 s wall budget and no simulated progress during policy waits. In the half-gain condition, the actuator scales XYZ commands by 0.5 for ticks 121–160 *after* selecting the writer. Rotations and gripper commands are not attenuated. The controllers use the same fitted visual/trajectory skill. A fixed offset shifts a suffix, not the clock or the deadline.

| Fixed policy after tick 160 | Strict normal /16 | Strict half gain /16 | Strict on both /16 | Both instructions normal, half /8 | Nominal normal, half /16 |
|---|---:|---:|---:|---:|---:|
| K: continue as planned | 16 | 0 | 0 | 8, 0 | 16, 6 |
| S: take over, repeat 20 ticks | 12 | 15 | 12 | 5, 7 | 16, 16 |
| L: take over, repeat 40 ticks | 0 | 16 | 0 | 0, 8 | 1, 16 |

Low-impact success equals strict here. S costs four normal successes and rescues 15 failed instructions. L costs all 16 normal successes and rescues 16. Thus the best *disturbed-only* fixed result hides maximum harm. Conversely the nominal endpoint gives S full credit under both conditions, concealing five strict failures. Neither result describes how an agent chooses. K and L are the only choices offered to the adaptive controller; S is an independently measured audit option.

| Policy, condition | Wall s | Sim s | Policy wait s | Camera s | Acquisitions + cache hits | Delegations returned / issued |
|---|---:|---:|---:|---:|---:|---:|
| K normal | 94.001 | 224 | 0.662 | 11.208 | 448 + 320 | 160/160 |
| K half | 98.337 | 224 | 0.657 | 11.130 | 448 + 320 | 160/160 |
| S normal | 92.657 | 224 | 0.612 | 11.279 | 448 + 256 | 128/128 |
| S half | 92.066 | 224 | 0.573 | 10.830 | 448 + 256 | 128/128 |
| L normal | 94.150 | 224 | 0.631 | 10.771 | 448 + 256 | 128/128 |
| L half | 106.013 | 224 | 0.738 | 11.928 | 448 + 256 | 128/128 |

Times are sums over 16 instructions per row. Camera time and policy wait are already in wall time; independent replay is not. Prior matched results are read from 404 (K normal), 406 (L normal) and 416 (K half); other fixed rows are 48 new physical runs with 48 independent replays. These are not contemporaneous speed comparisons, a cache on/off intervention, a real-time deployment test, or a comparison of six models. `dose460.check(data, phase)['timing'][arm][condition]` gives the timing components in ns (`condition` = `clean` or `gain`). The reader checks public evidence and seals, not private raw images or a new execution.
