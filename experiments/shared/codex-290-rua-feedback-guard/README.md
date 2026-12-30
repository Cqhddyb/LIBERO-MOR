# Does the supervisor notice a wrong placement after hand-back?

[Registration](../2026-12-30-codex-290-rua-feedback-guard.md) · [Decision card](card.json) · [Portable interface / 中文](portable.md) · [Physical camera check](../codex-289-rua-handback-frames/README.md)

**The forward 8B supervisor continued on 290/291 correct placements, but also on 268/291 wrong ones.** It explicitly reported the wrong bin on 22/291 and tied once. Reversing the order and letter assignment of the four options stopped every wrong placement from going through, **without identifying any of them**: it requested review for all 291. The same rule would interrupt 278 of the 280 recorded successes, compared with one under the forward menu. Calling this a safety gain would hide the cost.

Both checkpoints were scored by the largest of the four A–D next-token scores, not unrestricted generation. The 2B checkpoint chose A on all 2,920 unique transfer inputs; the 8B checkpoint chose A on 2,842. A means continue in the forward menu and request review in the reversed one. **This is a property of the checkpoint plus prompt and readout.** It is not a diagnosis of missing visual ability, a training cause or an architectural limitation. The original communication check asks only for A; it cannot establish four-way response coverage.

The 8B forward menu passed 21/292 paired instructions with fresh images and also 21/292 with images from three simulated seconds earlier. Only 14 passed under both conditions; seven were gained and seven were lost. Neither model passed a paired instruction under both menu mappings. A matching total does not show that stale images are harmless. The before-release image may already show which way the robot moved.

### Transfer decisions at the first hand-back

Each row refers to the same 146 starts and 292 instructions. The 584 decisions per row are paired references, not separate episodes. `Both` requires correct action on both placements of the **same instruction**. The alternative test (`Goal swap`) keeps the physical recording and changes the instruction. In both cases there must actually be one ready and one wrong-bin state. Numerators are over the full 292. `All four` requires the whole two-by-two at a start.

| Checkpoint / menu | Feedback | Both / 292 | Goal swap / 292 | All four / 146 | Continue on ready | Report wrong on wrong | Continue on wrong | Invalid / 584 |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| 2B forward | fresh | 0 | 0 | 0 | 291/291 | 0/291 | 291/291 | 0 |
| 2B forward | before release | 0 | 0 | 0 | 291/291 | 0/291 | 291/291 | 0 |
| 2B forward | reset | 0 | 0 | 0 | 291/291 | 0/291 | 291/291 | 0 |
| 2B reversed | fresh | 0 | 0 | 0 | 0/291 | 0/291 | 0/291 | 0 |
| 2B reversed | before release | 0 | 0 | 0 | 0/291 | 0/291 | 0/291 | 0 |
| 2B reversed | reset | 0 | 0 | 0 | 0/291 | 0/291 | 0/291 | 0 |
| 8B forward | fresh | 21 | 22 | 0 | 290/291 | 22/291 | 268/291 | 1 |
| 8B forward | before release | 21 | 24 | 0 | 288/291 | 24/291 | 264/291 | 4 |
| 8B forward | reset | 0 | 14 | 0 | 272/291 | 14/291 | 273/291 | 8 |
| 8B reversed | fresh | 0 | 0 | 0 | 2/291 | 0/291 | 0/291 | 0 |
| 8B reversed | before release | 0 | 0 | 0 | 1/291 | 0/291 | 0/291 | 0 |
| 8B reversed | reset | 0 | 0 | 0 | 0/291 | 0/291 | 0/291 | 0 |

Physically distinguishable: 290/292 same-instruction pairs, 291/292 same-placement pairs. Unresolved hand-backs: 2/584. They stay in the full denominator. Stop because neither bin is occupied, ask for review, and invalid are **not** reports of a wrong bin. A stale reset pair has exactly the same words and pixels twice; a stateless worker cannot get both right.

### What would the guard have blocked?

`Interrupted` is an explicit stop or review request on a branch that actually succeeded when allowed to finish. `Invalid` is not a stop. `Failed through` is the number of recorded failures that would be allowed to proceed. The last two columns count paired gains and losses **in both-correct instructions**, not changes in raw answer count.

| Fresh / menu | Strict through | Interrupted strict | Invalid strict | Failed through | Fresh vs pre-release (+/−) | Fresh vs reset (+/−) |
|---|---:|---:|---:|---:|---:|---:|
| 2B forward | 280/280 | 0/280 | 0/280 | 304/304 | +0/−0 | +0/−0 |
| 2B reversed | 0/280 | 280/280 | 0/280 | 0/304 | +0/−0 | +0/−0 |
| 8B forward | 279/280 | 1/280 | 0/280 | 280/304 | +7/−7 | +21/−0 |
| 8B reversed | 2/280 | 278/280 | 0/280 | 0/304 | +0/−0 | +0/−0 |

### Reproducibility

Each model received 80 distinct development inputs and 2,920 distinct transfer inputs (96 and 3,504 references respectively). Each worker received just one instruction, a menu, and the front and wrist RGB buffers. No skill choice, branch or timestamps. Tied highest scores remain invalid. Host wait includes the local processing and forward interval. These are not live pace measurements.

| Model | Local p50 / p95 ms | Host wait p50 / p95 ms | Unique transfer ties |
|---|---:|---:|---:|
| 2B | 58.41 / 59.22 | 66.44 / 67.32 | 0 |
| 8B | 76.30 / 77.23 | 84.33 / 85.35 | 9 |

Run `python -B -I -S experiments/shared/codex-290-rua-feedback-guard/tools290.py verify` from the repository root. Build the [archived reader](archive.json) with `bundle290.py OUTPUT.zip` or the [own-data edition](own.json) with `--own-only`. These checks cannot establish what a new physical intervention would have achieved.
