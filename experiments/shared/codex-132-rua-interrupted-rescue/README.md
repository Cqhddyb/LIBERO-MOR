# Can a different final action recover the interrupted trial?

[Registration](../2026-12-27-codex-132-rua-interrupted-rescue.md) · [Verified agent](../codex-131-rua-living-hybrid/README.md) · [Branch roster](freeze.json) · [Supplemental checks](branches.json.gz) · [Card](card.json)

On the four transfer layouts there were **11 strict failures in 16 interrupted
trials**. Five became strict successes by changing only the final action. The
other six had the wrong package; **neither** option at this point rescued them.
This is evidence about a specific menu at tick 240, not a causal account of why
the model chose a package and not a lower bound on all possible controllers.

| Interrupted conditions | Agent strict | Force direct | Force delegate | Switch rescues / observed failures |
|---|---:|---:|---:|---:|
| Development | 2/4 | 4/4 | 0/4 | 2/2 |
| Transfer, all | 5/16 | 10/16 | 0/16 | 5/11 |
| Transfer, correct routing and target held | 5/10 | 10/10 | 0/10 | 5/5 |

The last row is a subset, not another experiment. The agent had to reach each
state itself. A forced action is **not an additional agent result**. In the 16
transfer interruptions, the six sustained unrelated contacts also remained under
both final actions. Tolerant and strict counts agree in this subset.

## What is held fixed?

Match the visual skill estimate, selected tools, requested action prefix,
applied actions and simulator states at 140/220/240 ticks and actual contact
at 240. For the remaining 40 ticks either take over for 20 zero-motion opening
ticks then delegate the lift, or delegate a lift while preserving finger state.
Normal episodes are not rerun. Check [131](../codex-131-rua-living-hybrid/card.json)
for selectivity across normal and interrupted releases.

The 40 goal/action judgments reuse 20 factual judgments. Eight require only
rejudging an existing tape for a different target. The other 12 judgments need
10 distinct new suffixes: two of the motions are each assessed under two goals.
No image-based decision is rerun. The 18 supplemental checks each have a separate
CPU replay. A replay or rejudgment does not add a policy trial.

```sh
D=experiments/shared/codex-132-rua-interrupted-rescue
python "$D/freeze132.py"
python "$D/card132.py"
python -m unittest discover -s "$D"
```

These commands rebuild the joins and counts from published receipts, without a
GPU or checkpoint. To rerun physics you need the verified 131 request tapes,
130 estimates and identical CPU stack. `forks132.py --scan` binds the requested
prefix digests before the branch registry is frozen. `--stop 1` runs the pilot;
`--stop 18` requires the same roster and original pilot file digest. Do not
substitute a different controller, replay a pending request, or count the
reference controls as independent successes.
