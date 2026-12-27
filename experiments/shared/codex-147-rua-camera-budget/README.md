# Can evaluator camera overhead consume an agent’s wall budget?

[Registration](../2026-12-27-codex-147-rua-camera-budget.md) · [Deadline API](../../../scripts/vla_diag_rua_deadline.py) · [Pilot](pilot.json) · [Remaining pairs](pairs.json.gz) · [Cost card](card.json)

**Yes for wall cost; no timeout difference observed here.** Under the same
14-second deadline, caching reduced wall time in all 16 transfer comparisons.
The median within-pair reduction was **49.01%** (4.468 seconds saved in the
median pairwise difference). Camera-service wait fell by a median **59.93%**.
No deadline was missed in either arm. This is a fixed-workload measurement
of the evaluator, not an agent capability, success rate or deployment claim.

## What the agent would have received

Each episode allowed 280 control ticks at 20 Hz. Every ten ticks, including
0 and 280, three simulated readers each requested one front and one wrist
RGB image. The host rendered RGB and depth, but served only RGB. It blacked
out the front view at tick 140 before fan-out. Every reader mutated its own
copy. All three copies matched before mutation, including when obscured.
Cached frames expire on a tick change and never cross sessions or profiles.
No policy inference occurred.

| Split and mode | Complete including terminal frame | RGB delivered / captures | Returned grants | Wall total (s) | Camera wait within wall (s) |
|---|---:|---:|---:|---:|---:|
| Development, repeated | 4/4 | 696 / 696 | 108/108 | 42.446 | 35.515 |
| Development, cached | 4/4 | 696 / 232 | 108/108 | 20.030 | 13.100 |
| Transfer, repeated | 16/16 | 2,784 / 2,784 | 432/432 | 146.887 | 120.161 |
| Transfer, cached | 16/16 | 2,784 / 928 | 432/432 | 74.364 | 47.722 |

Transfer covers four routes in each of **four layouts of one workspace**.
Each layout contributes all four combinations of normal/blocked release and
retreat/retry, one combination per route. Do not compare these combinations
as if randomized within route. The cache switch is paired **within** route.
The faster arm stayed faster with either order: median wall reductions were
49.30% in the eight repeat-first pairs and 48.63% in the eight cache-first
pairs. For the four separate development pairs the median was 52.33%.
The wall totals above are not the denominators of the paired medians.

All 3,480 matched deliveries agreed across modes. All 40 timed streams
(11,200 executed ticks) matched 20 independent full no-camera replays and the
verified [rebuild](../codex-139-rua-clean-rebuild/README.md). The original
blocked gripper interval was retained. Retry uses direct control at 241–260;
all other ticks use ten-tick grants. These 1,080 hand-backs count grants, not
high-level replans or task successes. Only 20 underlying routes were used.

## Use the deadline correctly

```python
from scripts.vla_diag_rua_deadline import CommandWindow, WallDeadline

# Create before the first read. The evaluator owns renderer, clock and callbacks.
host = CommandWindow(text, initial, step, frames=frames, budget=280,
                     wall_ns=14_000_000_000)
# ... read(), issue(), submit() as in the action-ticket example ...
# Only after the last tick returned successfully, if final observations are allowed:
try:
    front = host.read_final('agentview', frame=280, profile='public')
except WallDeadline:
    record_missing_terminal_frame()  # not an inference or physical failure
```

[Ordinary commands and lost receipts](../codex-125-rua-deadline-receipts/README.md)
remain unchanged. `read_final` reuses the original wall clock, checks it
again after capture and does not reopen the action channel. It does not time
or authorize any subsequent declaration call. A caller must budget that
separately within the same overall limit. Report physical ticks completed,
final observations delivered and declarations received as different events.

The timer runs from host creation through the final admission/reply check.
It excludes setup, reset, renderer construction, teardown and independent
replay. Camera wait includes service time on hits and misses and **overlaps**
wall time. A tick admitted before expiry can return after the deadline. Never
compare truncated runs as if completing the same workload. This is an episode
wall cap, not a guarantee of real-time control at every tick.

## Verify or reproduce

```sh
D=experiments/shared/codex-147-rua-camera-budget
python "$D/card147.py"
python -m unittest discover -s "$D"
python scripts/vla_diag_rua_audit.py
```

These commands verify public receipts; they do not rerender. For new timings,
complete the [asset-only rebuild](../codex-139-rua-clean-rebuild/README.md)
first. Keep its CPU-only software EGL environment and verified `$WORK/bank`.
Use a new private directory. Inspect the pilot and only then use **your own**
pilot digest including LF. Never overwrite a partial result.

```sh
set -eu
D=experiments/shared/codex-147-rua-camera-budget
R="$WORK/camera-budget"
python -B "$D/run147.py" "$R" --bank "$WORK/bank" --pilot
PIN=$(sha256sum "$R/0/pair.json" | cut -d' ' -f1)
python -B "$D/run147.py" "$R" --bank "$WORK/bank" --finish "$PIN"
python -B "$D/card147.py" --fresh "$R"
```
