# Live RUA takeover: alias versus a literal command

[Registration](../2026-12-27-codex-116-rua-live-takeover.md) · [Frozen roster](freeze.json) · [Recount](card116.py)

In [112](../codex-112-rua-hybrid-parity/README.md) the host replayed predetermined
commands. Here Qwen3-VL-8B chooses the object, responds to a keep/change request,
chooses whether to take over after placement and then declares DONE or FAILED.
Every episode starts **before pickup**. The agent has two RGB views, measured
opening, instructions and history. The frozen skills use calibrated RGB-D
estimates. Neither agent nor skills receive target truth or the score.

At tick 240 the [policy](worker116.py) chooses between two actions:

- **Direct override:** open the gripper in place for 20 ticks, then delegate a
  20-tick lift. Request it as `RETRY` in the alias condition or output
  `[0,0,0,0,0,0,-1]` in the literal condition. The [decoder](../../../scripts/vla_diag_rua_takeover.py)
  accepts only that normalized vector. No repair or pose conversion.
- **Delegate:** `RETRACT` sends the existing 40-tick lift with unchanged finger
  command. An invalid choice is recorded separately and runs the safety hold.

The model controls **one** bounded direct command, not an arbitrary trajectory.
The [physical host](peer116.py) grants one writer at a time. Its historical
placement receipt states the executed interval, who regained control and
`outcome=unverified`. It never predicts release. Both prompts offer the same
physical actions; only the requested direct syntax changes. The token budget
is matched (12/12/32/12); prompt lengths and generated lengths need not match.
The terminal prompt uses canonical action history in both arms. These are
related starts on a single tabletop, not independent scenes or a speed test.

## Recount and reuse

```sh
D=experiments/shared/codex-116-rua-live-takeover
python "$D/card116.py"
python -m unittest discover -s "$D"
```

The public check validates the [ledger](episodes.json.gz) and rebuilds the
[card](card.json) without weights or simulation. It cannot regenerate private
images. The isolated policy test uses synthetic images to exercise IPC for both
syntaxes, invalid recovery and the final report. For new measurements, register
separate identities, directories and a roster. Never edit the published gates.

For authorized replication use the offline model and software EGL environments
from [100](../codex-100-rua-atlas-8b-live/README.md) with the new executables:

```sh
MODEL='["/path/model/python","-u","experiments/shared/codex-116-rua-live-takeover/infer116.py","/path/checkpoint"]'
PHYS='["/path/sim/python","-u","experiments/shared/codex-116-rua-live-takeover/peer116.py","--run","/path/new-pilot","--source","/path/vision"]'
python "$D/exam116.py" /path/fresh-ledger --model "$MODEL" --physics "$PHYS" --stop 4
```

Verify the pilot before `--stop 32`, with the same ledger and a new physics
output path. A pending attempt is a hard stop. The independent 031 no-render
replay recomputes the command/state digests, process and physical labels for
each episode. Lockstep pauses during inference; final declaration wait is extra.

## Results

| Interface | Direct writes (20 ticks) | Normal strict | Interrupted strict | Both choices appropriate | Strict overall | False DONE / DONE | FAILED / strict |
|---|---:|---:|---:|---:|---:|---:|---:|
| Alias | 4/16 | 6/8 | 4/8 | 4/6 | 10/16 | 2/4 | 8/10 |
| Literal | 0/16 | 6/8 | 0/8 | 0/6 | 6/16 | 2/3 | 5/6 |

The model chose a valid action every time. It **never attempted the literal
vector**: all 16 literal-format decisions were valid delegations, not rejected
vectors. The four alias takeovers all followed interrupted releases, executed
the same 20-tick direct block and reached strict success. Neither arm took over
on any normal release. All 16 matched across formats through tick 240. The 12
same-choice pairs also matched in physical result and terminal observation.
The literal question cost 12 extra input tokens on each pair; this measures
interface sensitivity, not a pure token-length effect or inability to emit JSON.

Both arms picked correctly on 12/16, routed to the right destination on 16/16
and had four trials with other-object contact of at least three ticks. Two
pairs per arm lacked the target in the interrupted gripper; their four trials
per arm remain in overall success. Relaxed and tolerant counts equalled strict
here. Strict20 was 10/10 and 6/6 where observable. The two arms share 16
conditions, not 32 independent problems.

All 96 grants returned. Of these, 64 allowed another control decision and 32
ended at the horizon. All 32 independent replays matched (8,960 action ticks;
128 fresh calls). Control wall time was 331.126 s, including 252.197 s blocked,
versus 448 s simulated. Final observation and declaration added 72.603 s.
This is a local software-rendered development result, not a leaderboard claim.
