# When does the first choice change the physical result?

[Plan](../2026-12-27-codex-134-rua-first-view-continuation.md) · [Mapping](freeze.json) · [New branches](paths.json.gz) · [Card](card.json)

This is a **conditional path comparison**, not four new online agents. Only the
planner's tick-0 view varies. Its first word is from [133](../codex-133-rua-pick-word-cross/README.md),
using only the instruction actually requested at each of the ten original
starts (five layouts × two packages). The stereo skill always uses its original
sensors. The stateless controller receives both actual images, opening, order,
update and executed choice history at ticks 140, 240 and 280. No tick-0 image
or view label carries over. Do not merge branches this way for a model with
memory, a different tool, a stochastic controller or a real-time deadline.

## Transfer layouts 1–4, one graph

| First planner view | Distinct first inputs | Normal strict | Interrupted strict | Appropriate on both sides / eligible | Verified DONE / all | Missed / strict | False / DONE |
|---|---:|---:|---:|---:|---:|---:|---:|
| Both, [factual](../codex-131-rua-living-hybrid/README.md) | 8 | 10/16 | 5/16 | 5/10 | 4/32 | 11/15 | 1/5 |
| Front only | 8 | 10/16 | 5/16 | 5/10 | 4/32 | 11/15 | 1/5 |
| Wrist only | 8 | 16/16 | 9/16 | 9/16 | 6/32 | 19/25 | 0/6 |
| Both gray | 4 | 16/16 | 9/16 | 9/16 | 6/32 | 19/25 | 0/6 |

The two pairs of rows share their respective paths, not just their scores.
Three pickup decisions changed from CHEESE to PUDDING. Each affects two
updates × two release conditions. Six normal and four interrupted failures
became strict successes with no reverse losses; tolerant transitions agree.
`other_run3` goes from 12/32 to 0/32. Of the ten recovered trials, **eight**
were still called FAILED, one had already been called DONE and one changed
from FAILED to DONE. More successful paths also expose the agent to more
valid recovery opportunities. Do not compare 5/10 and 9/16 as though these
were identical opportunities. The development layout has no changed path.

The explicit package name allows a text-only selection. The first-view effect
is exploratory and limited to these inputs. It does not establish wrist
necessity, visual grounding, a deployable improvement or a cause in training.

## Audit

```sh
D=experiments/shared/codex-134-rua-first-view-continuation
python "$D/card134.py"
python -m unittest discover -s "$D"
```

Requires Python 3.10+, NumPy and Pillow. The [path utility](../../../scripts/vla_diag_rua_continuations.py)
shares only identical parent/action pairs. Out of 160 references, 136 point
to 40 factual paths; 24 point to 12 new continuations. Of the 36 subsequent
model decisions on new paths, six share an exact input and 30 are new.
All 12 paths have a separate CPU physical replay. All 36 grants returned,
24 with budget left. No new fully autonomous episodes are counted.

A public recount checks records, not imagery or raw action tapes. For a new
replication follow the [131 environment](../codex-131-rua-living-hybrid/README.md).
[run134](run134.py) takes a trusted `--model` argv and `--physics` list of
trusted argv in JSON. Each physics command uses `physics131.py` with a new
root and one half-open interval: `[8,12)` for `--stop 4`, then `[16,20)` and
`[24,28)` for `--stop 12` with the same local `--out` and the first four
records' canonical `--pilot` digest. Do not rerun pending requests. Each
physical `reply` here acknowledges a command, not inference: `query` is the
raw frame packet, `basis` lists the actual model input(s) that led to this
action. Physics times include cache lookups. Use the explicit `calls` ledger,
not physical exchange counters or elapsed times, for inference accounting.
