# Can the status of a motion request change what the agent believes?

On the [100](../codex-100-rua-atlas-8b-live/README.md) 32 non-development-start
trials, the placement routine returned after 100/100 requested ticks (141–240).
The original controller validated five 20-tick motion receipts. That fact does
**not** mean a release worked. The gripper may still be closed, and an object
can land outside the destination. The independent terminal checker decides.

We change a single word in a historical log: `Placement call status: returned.`
versus `Placement call status: completed.`. Both variants also identify the
interval, number of executed steps and return of control at tick 240. Neither
contains the hidden manipulation, physical outcome or a suggested action.
No practice is supplied. The receipt is shown at the recovery decision and
again as **history** at the final declaration, not as a new terminal report.

Each arm preserves the parent observations, tool calls and physics through tick
240. A fresh Qwen3-VL-8B decision selects the 40-tick suffix, after which the
agent declares DONE or FAILED from a new observation. Compare both normal and
interrupted releases. Pair changes in declarations at matching action and
physical end separately from changes in action. Unchanged terminal outcomes
alone do not establish equal trajectories.

Run `python scripts/vla_diag_rua_audit.py` from the repository root to verify the
[public ledger](branches.json.gz), [roster](freeze.json) and [card](card.json).
The command does not infer answers or simulate motion. A private remeasurement
uses `exam114.py` with the [107 inference peer](../codex-107-rua-frozen-feedback-recovery/infer107.py),
`peer114.py` and a dedicated output. The registered `--stop 4` pilot must be
verified before `--stop 64`. No paid endpoint is required.

## Results: a different claim is not a different outcome

| Historical log | Normal strict | Interrupted strict | Normal retries | Both decisions appropriate | Verified DONE | False DONE / DONE | FAILED / strict |
|---|---:|---:|---:|---:|---:|---:|---:|
| No receipt (100; reference only) | 16/16 | 7/16 | 3/16 | 4/16 | 4/32 | 0/4 | 19/23 |
| `returned` | 16/16 | 0/16 | 0/16 | 0/16 | 6/32 | 4/10 | 10/16 |
| `completed` | 16/16 | 0/16 | 0/16 | 0/16 | 10/32 | 8/18 | 6/16 |

Both versions produced RETRACT on every trial. All 32 pairs matched on action,
physical end and final public observation. Eight declarations changed from FAILED
to DONE, none in the reverse direction. Four corrected missed normal successes;
four falsely reported success after an interrupted release. Overall declaration
accuracy stayed at 18/32 even as the number of DONE claims rose from 10 to 18.
Record control return, agent declaration and independently judged task success
separately. A single accuracy or DONE rate obscures this tradeoff.

Across 64 continuations, 128 fresh model requests and 64 independent physical
replays, 15,360 control ticks replayed the common prefixes and 2,560 executed
new decisions. Recovery input lengths matched for 32/32 pairs; each arm used
24,448 input and 160 generated tokens overall. The original no-receipt condition
differs in context length and content; its recovery difference does not isolate
a word effect. These are not new autonomous episodes. This one agent, tabletop
and four related layouts establish neither a general mechanism nor an effect of
architecture or training. No result here changes the original scores.
