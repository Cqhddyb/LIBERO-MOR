# Does a change of writer change the robot's motion?

[Protocol and exclusions](../2026-12-28-codex-188-rua-live-learned-handoff.md) · [Roster](plan.json) · [Screened results](screened.json) · [Online command host](../../../scripts/vla_diag_rua_live_handoff.py) · [Pair comparison](../../../scripts/vla_diag_rua_writer_check.py)

**Separate changing the authorized writer from requesting a new plan.** We used the same learned MolmoAct2 controller on both sides. Unlike [fixed-command replay](../codex-160-rua-midchunk-handoff/README.md), every arm made its own online predictions from the current observation. The worker did not see the arm label, time of hand-back, ticket or evaluator. A forced writer schedule is a control for the interface, **not** an autonomous planning result or a Direct versus Hybrid leaderboard.

## Four arms per request

Both cameras, proprioception, instruction, worker reset and start are identical within each group. The worker returns ten normalized float32 commands at a time. The evaluator checks all seven channels against the backend at each physical tick. Each ticket covers at most one block and a delegated ticket returns when that block ends. The whole episode has 280 ticks at 20 Hz lockstep and one 120 s guard from opening the command window through final acknowledgement.

- **DD:** direct before and after the boundary. **SD:** delegated before the boundary and direct afterwards. Both roles use one worker in an arm, with no worker reset at hand-back.
- **140:** after fourteen whole blocks, both paths query from the same new observation as in native inference.
- **145:** both paths apply only the first five actions of block 15. They discard its tail, query again from the current observation and use only five actions from the final block. This changes the inference schedule even in DD. There are 29 calls instead of 28 but no extra physical time.

## What was observed

We registered 32 requests at eight starts from [182](../codex-182-atlas-molmo-workspaces/README.md). All **128** arms have a complete action and state replay in a separate CPU process. Two end-of-run device checks failed: [slot 18](quarantine18.json) and [slot 64](quarantine64.json). Their original receipts remain in the interrupted shards. We did not rerun those actions. **126** arms passed both device checks. We withheld all four arms of each affected request from the comparison, leaving **120 arms on 30 requests**, not 128 independent observations. Seven of eight requests remained for each of main and kitchen; eight of eight remained for living and study. The checks are at the boundaries, not continuous monitoring.

| Arm | Policy calls | Delegation returns | Strict / 30 | Tolerant / 30 | First pass / 30 | Wall s | Waiting s |
|---|---:|---:|---:|---:|---:|---:|---:|
| DD140 | 840 | — | 9 | 9 | 6 | 731.769 | 579.100 |
| SD140 | 840 | 420/420 | 9 | 9 | 6 | 732.310 | 579.440 |
| DD145 | 870 | — | 8 | 8 | 6 | 753.787 | 600.277 |
| SD145 | 870 | 450/450 | 8 | 8 | 6 | 752.908 | 599.607 |

Within a boundary, all **60/60** DD–SD pairs had identical actions, state streams and physical receipts. Across 1,710 matched queries there were no differing input packets, predicted blocks or transmitted slices. Every counted delegation returned with physical time remaining. Both 140 arms reproduced the original native physical receipt on 30/30 requests. Wall times are per-arm sums over 420 simulated seconds; waiting is **inside** the wall interval. They exclude reset, model startup and independent replay. The host acknowledgement interval is a separate measurement, not an extra charge.

Moving the boundary from 140 to 145 preserved the first 145 commands and states but changed all 30 full tapes and state streams on each path. Strict outcomes changed on just one request (eight successes in both, one loss, no gains). For the living-room soup-to-basket request in group 13 both runs recorded first grasp at tick 130. The first goal observation shifted from tick 227 to 274; the second did not sustain the final window. These paired observations do not establish a general effect of replanning, let alone a benefit or penalty for delegation. The two writer paths are not independent replications of this contrast.

## Recount or test an integration

From the repository root, Python 3.10+ with NumPy and Pillow. No GPU or worker is invoked:

```sh
D=experiments/shared/codex-188-rua-live-learned-handoff
python "$D/screened188.py" --export new-wires
python scripts/vla_diag_rua_writer_check.py new-wires/00-145-DD.json new-wires/00-145-SD.json
python -m unittest discover -s "$D"
```

[The screened audit](screened188.py) binds original and interrupted shards, checks the two previously registered exclusions, refuses incomplete coverage and reports the paired subset. The original [all-exclusive validator](card188.py) cannot certify this experiment and must not replace the screened audit. The exported public hashes allow comparison, not regeneration of private action tapes.

For your own controls, bind the start, instruction, model revision and reset; start each arm from a fresh equivalent handover. The trusted host calls `execute(path, cut, instruction, initial, step, predict)` in [the online adapter](../../../scripts/vla_diag_rua_live_handoff.py). `step` advances exactly one physical action and returns the new observations. `predict` must allowlist the worker's channels and return the SHA-256 of the actual input packet plus the fresh float32 block. Do **not** pass raw simulator observations, functions or tickets to the worker. [The runner](run188.py) illustrates the boundary and a separate CPU replay. Persist a new reservation before entry and never retry an uncertain action. Compare only the returned wire receipts with `compare_writers`; this helper does not check start equivalence, physical success, weight authenticity or unreported sensor access on your behalf.
