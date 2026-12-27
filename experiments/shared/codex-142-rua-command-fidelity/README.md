# Does motion precision change a fixed skill's outcome?

[Study log](../2026-12-27-codex-142-rua-command-fidelity.md) · [Codec](../../../scripts/vla_diag_rua_command_codec.py) · [Counts and errors](card.json) · [Paired receipts](groups.json.gz)

This control holds the high-level route, stereo estimate, low-level controller,
lease boundaries and 280-tick budget fixed. The controller still responds to
its **current** observations. The reference is the [rebuilt bank](../codex-139-rua-clean-rebuild/README.md),
not an extra set of agent trials. Each trial is scored against the selected
route itself. Do not interpret 48/64 as a planner's autonomous success rate.

| Transfer, 16 matched routes per row | Continuous | 255 levels | 15 levels |
|---|---:|---:|---:|
| Normal, retreat | 16 | 16 | 16 |
| Normal, reopen and retreat | 16 | 16 | 16 |
| Blocked, retreat | 0 | 0 | 0 |
| Blocked, reopen and retreat | 16 | 16 | 16 |

Strict and tolerant counts agree here. There were **no individual gains or
losses**, not just a tie in totals. All transfer paths had a stable grasp;
none had three consecutive ticks of robot contact with an unrelated object.
Counting the common prefix only once per route, at tick 240 both fingers
still contacted the target on 16/16 blocked releases and 0/16 normal ones
for each precision. In the separate development layout, strict and tolerant
were each 12/16 for all three modes. The four transfer layouts have four
routes each, not 64 independent initial states. The failure to see a score
change is not evidence of equivalence at other precisions or for other skills.

The diagnostic matters even at equal SR. In **each** intervention 17,280 of
17,920 transfer ticks changed at least one motion value. All 64 state streams
and subsequent servo request streams differed from the reference. The RMS
transmission errors were 0.0022004 and 0.0402240 respectively (107,520
normalized motion values per mode). Compare the pre- and post-codec requests
**at the same tick**, not commands from two diverging trajectories.

## What changes

The host receives float32 commands. For each of the first six normalized OSC
axes, multiply in float64 by 127 or 7, round to nearest, ties to even, divide by
the same scale and cast to float32. The gripper channel is bit-preserved. The
separate blocked-release intervention acts *after* transport at ticks 221–240.
At 240 the controller either delegates 40 retreat ticks or takes over to open
for 20 ticks and delegates the remaining 20. Each path has two actionable
returns and one final lease closure. No delay, clipping, dropped commands,
whole-body control or new planner calls are involved. These are synthetic
sensitivity tests, **not** the encoding of any outside system.

## Verify from the repository root

```sh
D=experiments/shared/codex-142-rua-command-fidelity
python "$D/card142.py"
python -m unittest discover -s "$D"
```

This recounts the 80 original branches, the 4 identity checks, the 8 precision
pilots and the remaining 152 precision branches from public receipts; the 4
identity checks are not additional reference scores. It does not simulate.

For fresh physics, first complete [the Linux rebuild](../codex-139-rua-clean-rebuild/README.md).
Keep that environment, its verified `$WORK/bank` and a fresh private output
path. The headless controller starts a **separate** controller-free simulation
from each transmitted command stream. Only advance after each preceding
command succeeds; do not reuse incomplete paths or modify the reference.

```sh
set -eu
D=experiments/shared/codex-142-rua-command-fidelity
R="$WORK/precision"
test ! -e "$R"
run() { python -B "$D/exam142.py" "$R" "$@" --bank "$WORK/bank"; }
pin() { sha256sum "$R/$1-0/group.json" | cut -d' ' -f1; }
run f32 --group 0
C=$(pin f32)
for m in q127 q7; do run "$m" --group 0 --calibration "$C"; done
for g in $(seq 1 19); do
  for m in q127 q7; do
    run "$m" --group "$g" --calibration "$C" --pilot "$(pin "$m")"
  done
done
python -B "$D/card142.py" --verify-run "$R"
```

The last command reads both private streams for every path, checks the codec,
reapplies the gripper intervention, checks the applied-command and prefix
digests and compares all receipts to the publication. Exact matches require
the reference physics stack. Never export raw commands or hidden state to a
worker. Differences on another stack are not model failures.
