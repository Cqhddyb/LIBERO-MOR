# Did the router choose the wrong skill, or did the right skill fail?

[Registration](../2026-12-30-codex-285-rua-physical-tools.md) · [Card](card.json) · [Portable protocol / 中文速查](portable.md) · [Event API](../../../scripts/vla_diag_rua_physical_tools.py)

**The selected tool failed the user’s goal on 792 of 1,168 opportunities with the forward menu. On 767 of those same starts the intended tool succeeded.** Of those 767, 709 had a different valid selection and 58 had an invalid tie. On the remaining 25, none of the four measured tools achieved the user’s goal. This is a comparison of recorded trajectories from the same initial state, **not** a successful retry after a mistake or an online Hybrid success rate.

## What the four measured branches buy us

These are the [2B router's archived decisions](../codex-283-rua-visual-tool-binding/README.md) on 146 transfer starts (42 object combinations outside development) with a fixed privileged geometry controller. Each cell uses the [same pair of physically exchanged layouts](../codex-282-rua-square-swap/README.md) and the same four user requests. `strict` requires both desired predicates and no monitored finger contact throughout the last ten ticks. Re-evaluate all streams for the **user's** goal, even when the controller was told to do something else. Unknown or missing receipts are errors. Tied tool choices stay in the denominator as non-executions.

| Menu / input | Correct tool / 1,168 | Correct but failed | Wrong but succeeded | Invalid | Strict / 1,168 | Failed, intended tool would pass | Split strict on both / 292 | Same bin strict on both / 292 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Forward / both | 389 | 13 | 0 | 59 | 376 | 767 | 5 | 33 |
| Reversed / both | 585 | 4 | 0 | 16 | 581 | 562 | 1 | 142 |
| Forward / gray | 805 | 13 | 0 | 34 | 792 | 351 | 0 | 246 |
| Reversed / gray | 520 | 4 | 0 | 58 | 516 | 627 | 0 | 154 |
| Intended tool (evaluator only) | 1,168 | 25 | — | 0 | 1,143 | 0 | 280 | 279 |

The physical control could complete **both layouts for 280/292 split instructions**, not 292. The router chose correctly twice for 6/292 with the forward menu and 1/292 with the reversed menu; after execution 5/292 and 1/292 remained. In neither menu could a constant-image decision solve a split pair. No model condition completed all eight cells at one start. The two menus, blank images and repeated references do not add rollouts. The two-stage calculation is possible here because each independent, stateless choice selects exactly one deterministic branch with no subsequent decisions.

## Physical record

* The original side reuses **600** trajectories from [267](../codex-267-atlas-tabletop-witness/README.md) and [270](../codex-270-atlas-destination-square/README.md). All passed by construction. The parent had preselected physically demonstrated layouts, so the difference to the exchanged side is **not** an unbiased estimate of difficulty.
* On the exchanged side, **600 new** CPU-only trajectories ([16 pilot](pilot.json.gz), [584 remaining](rest.json.gz)) used the same geometric skills. One independent process pool replayed the original continuous action tapes without regenerating commands. The action, state and event digests matched for all 336,000 ticks (560 per trajectory at 20 Hz). Replays are not extra trials. Neither actions nor privileged geometry were given to the router.
* All 150 starts remain. Exactly 133 achieved strict endpoints for all four intended assignments, nine for three, five for two and three for one. Across 600 branches, 598 transported both objects, 572 finished strict, 570 had sufficient follow-up after first strict and all 570 held for the next 20 ticks. Full witnesses additionally require both transports, direct support and no opposite-bin predicate: 569/600. Original vs exchanged start eligibility, physical controllability, and model behavior must not be conflated.
* A wrong shared-bin choice can change the bystander set. We recompute `other_run3` from contacts for the requested bins. We do **not** reuse collateral displacement summaries for a different bystander set. This panel does not estimate relaxed success, wall-clock throughput or performance on training-unseen objects.

## Reproduce or evaluate another supervisor

Repository root, Python 3.10+, standard library:

```sh
D=experiments/shared/codex-285-rua-physical-tools
python -B -I -S "$D/tools285.py" verify
python -B -I -S "$D/recount285.py"
python -B -I -S "$D/bundle285.py" RUA-Physical-Tools-285.zip
```

[ZIP manifest](archive.json): SHA-256 `90a46927e51c57da39c10d7e27e22092851310d83490fd7e1acf3b4728bfaa30`, 60 entries, 2,138,086 bytes. Run `python -B -I -S physical.py verify` after extraction. [Use your own sealed router file](portable.md) without reissuing a single question. Includes an input integrity check for the [fault control](../codex-286-rua-frame-archive/README.md). No private frames, simulator, model or weights included.
