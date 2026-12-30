# Can the same supervisor choose the tool and recognize its failure?

[Registration](../2026-12-30-codex-291-rua-delegation-chain.md) · [Card](card.json) · [Reader / 中文](portable.md) · [Initial choice](../codex-284-rua-paired-routers/README.md) · [Post-delegation decision](../codex-290-rua-feedback-guard/README.md)

**On 292 exchanged split instructions, the 8B forward supervisor chose the right tool 77 times. It passed both feedback decisions on 21 instructions. Not one of those 21 was among the 77.** This does not mean the robot never completed a task. On 72 of the 77 correct selections the original tool reached strict success, and the supervisor indicated continue for all 72. None simultaneously passed the matched opposite-placement check.

On the 209 cases where that supervisor selected the opposite split tool and the first object was demonstrably in the wrong bin, it explicitly reported the error 22 times, continued 186 times, and tied once. This is distinct from 22/291 across **all forced wrong-bin states**. The reversed menu elicited no explicit wrong-bin reports but would block all 15 originally successful selections under that menu. A table of stop rates alone obscures this behavior.

This is a conjunction of **separate, stateless choices** on the same task and measured action tapes. The second prompt gives no first choice, history or tool identifier. The first question names tools; the second names decisions, using their own letter mappings. It is neither the success rate of a live agent nor evidence about why the two sets are disjoint. With both menus and all three camera conditions the joint count was zero for both checkpoints. In particular, the 2B checkpoint chose A throughout the second test. Retain the component scores; this hard intersection is a stress test, not a replacement leaderboard.

### Same exchanged layout, same instruction, fresh feedback

| Model / menu | Initial correct | Initial correct and original strict | Feedback pair | All three | Both instructions / 146 | Object pairs with ≥1 joint hit / 42 | Both goals across all four surfaces |
|---|---:|---:|---:|---:|---:|---:|---:|
| 2B forward | 122 | 114 | 0 | 0 | 0 | 0 | 0/28 |
| 2B reversed | 1 | 1 | 0 | 0 | 0 | 0 | 0/28 |
| 8B forward | 77 | 72 | 21 | 0 | 0 | 0 | 0/28 |
| 8B reversed | 16 | 15 | 0 | 0 | 0 | 0 | 0/28 |

The first four counts use all 292 intentions. Intended execution passed for 280/292; 280/292 also have a physically distinguishable pair. A pair of objects is not a new pair on a different work surface. Literal four-surface coverage uses only the 28 combinations represented on all four. Each leave-one-surface count and denominator is in the card.

### Is the hand-back of the original choice observable?

| Model / menu | Chose split | Chose same bin (no frame) | No dispatch | Would interrupt strict | Invalid on strict | Wrong split & misdelivered: reported | Wrong split & misdelivered: continued |
|---|---:|---:|---:|---:|---:|---:|---:|
| 2B forward | 282 | 0 | 10 | 0/114 | 0/114 | 0/159 | 159/159 |
| 2B reversed | 292 | 0 | 0 | 1/1 | 0/1 | 0/290 | 0/290 |
| 8B forward | 287 | 0 | 5 | 0/72 | 0/72 | 22/209 | 186/209 |
| 8B reversed | 291 | 0 | 1 | 15/15 | 0/15 | 0/274 | 0/274 |

The first three columns sum to 292 in each row. The remaining columns are conditional on the measured branch, not the whole test. Requesting review and reporting an object in neither container are distinct from reporting a wrong placement. A missing view for a shared-bin selection does not imply a missed error. No correction was executed.

From the repository root, run `python -B -I -S experiments/shared/codex-291-rua-delegation-chain/recount291.py` for the independent four-score and tick-set checks. Use `bundle291.py OUTPUT.zip` for the [combined package](archive.json) with the external feedback worker example. This does not require a simulator or a model.
