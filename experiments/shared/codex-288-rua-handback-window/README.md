# Where did the first delegation go wrong?

[Protocol](../2026-12-30-codex-288-rua-handback-window.md) · [Counts and strata](card.json) · [Reusable window scorer](../../../scripts/vla_diag_rua_handback_window.py) · [Source bank](../codex-285-rua-physical-tools/README.md)

**For the 8B forward menu, 269 of the 299 failures with a successful alternative from reset already had the first object in the opposite bin at hand-back.** A different first choice might have helped. Nothing in those trajectories shows that swapping the second half of the skill would help. Of the 22 failures where the first object met its target at both windows but the second did not, 12 were sent to the wrong second bin and 10 selected the intended tool. Count the physical outcome separately from the command.

### Real images, transfer only, 1,168 references per row

| Supervisor and menu | Strict | No dispatch | First uncertain | Wrong first bin | First or contact late | Only second missing |
|---|---:|---:|---:|---:|---:|---:|
| 2B forward | 376 | 59 | 4 | 498 | 7 | 224 |
| 2B reversed | 581 | 16 | 5 | 422 | 0 | 144 |
| 8B forward | 844 | 17 | 4 | 275 | 6 | 22 |
| 8B reversed | 706 | 15 | 5 | 355 | 5 | 82 |

At 20 Hz, evaluate the first requested object **in the user's instruction order** over ticks 271–280, inclusive. Require its predicate and no monitored finger contact throughout. An opposite-bin predicate alone with free fingers is a wrong placement. Neither or both stable, or contact, is uncertain. First score the original strict endpoint (both predicates and free fingers, ticks 551–560). Only for failures, assign the other columns in order. Late loss includes contact and does not necessarily indicate a dropped object. Two passing windows do not imply continuous retention. Each row also contains one strict success that was uncertain at the midpoint. Do not automatically cancel such cases without measuring the cost.

### A nominally identical first destination does not make a shared prefix

All 600 exchanged tapes matched the original complete 560 × 7 float32 commands. Pair by reset and first destination, varying only the second destination. The first 280 commands were identical in **0/8 development and 0/292 transfer pairs**. The shared-bin controller reserves space for a second placement. The [commitments](prefixes.json.gz) document the command comparison, not an inference about equality of states. Do not splice trajectories by bin, scene name or starting seed.

This is an offline check on the same 1,200 branches and the archived 2B and 8B choices. It does not measure online hand-back, closed-loop recovery or independent new rollouts. Original layouts had been selected for demonstrated physical feasibility. The action audit covers exchanged layouts only.

```sh
D=experiments/shared/codex-288-rua-handback-window
python -B -I -S "$D/audit288.py"
python -B -I -S -m unittest discover -s "$D"
```

The offline check uses only the standard library. It independently re-reads the four logits and tick sets, validates the frozen physical receipts and compares prefix hashes. It cannot establish raw action provenance without access to the private tapes. For your own 560-tick records use `first(goal, streams)` or `diagnose(goal, chosen, options)` in the window scorer. Each entry in `options` is keyed by the actual command in object order, not tool letter. Validate the five contact streams, four atoms and episode identity against the host record before calling it.
