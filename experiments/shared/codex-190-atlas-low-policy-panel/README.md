# MolmoAct2 on a coffee table and on the floor

[Protocol](../2026-12-28-codex-190-atlas-low-policy-panel.md) · [Frozen requests](plan.json) · [Card](card.json) · [Reset checks](../codex-187-atlas-low-workspaces/README.md) · [Physical witnesses](../codex-189-atlas-low-robot-witness/README.md)

At each start the robot received four separate single-object requests (each object to either destination) and two opposing two-object assignments. All ten object pairs with **both** witnessed assignments in **all four** cells were included. The plate was always present. The second destination was a basket or a wooden tray. Witnesses are feasibility checks, never observations or demonstrations for the model.

## Recount

```sh
D=experiments/shared/codex-190-atlas-low-policy-panel
python "$D/card190.py"
python -m unittest discover -s "$D"
```

Use the repository root, Python 3.10+, NumPy and Pillow. The public checker verifies the roster, start receipts, reset and camera commitments, issued query ticks, physical summaries, clocks and replay digests, then rebuilds the card. It does not rerun private command streams. In the original experiment all **240/240** trials had a separate CPU replay of the complete motion and state stream and passed device checks at the boundaries. The six pilot requests count once. Do not issue these keys again.

## What changed across workspaces?

| Workspace | Second destination | Single strict | Single tolerant | Single first pass | Dual strict |
|---|---|---:|---:|---:|---:|
| Coffee table | Basket | 2/40 | 2/40 | 0/40 | 0/20 |
| Coffee table | Wooden tray | 5/40 | 5/40 | 0/40 | 0/20 |
| Floor | Basket | 6/40 | 6/40 | 4/40 | 0/20 |
| Floor | Wooden tray | 6/40 | 6/40 | 6/40 | 0/20 |

Only **3 of 80** matched single instructions succeeded strictly in both workspaces. Four succeeded only on the coffee table, nine only on the floor, 64 in neither. Pairing fixes the object pair, receiver type and instruction, not geometry or viewpoint. This is not a height-only intervention. The 19 single successes covered 14 of 40 starts and 8 of 18 single-goal meanings. The whole panel has 40 graphs, 240 scene–instruction combinations and 58 meanings already in Atlas, not 240 new meanings or verified training holdouts.

* **Single:** Of 160 requests, 84 had no target finger contact, nine had contact but no stable grasp, 46 had a grasp but never completed strictly, two completed strictly and lost it by the end, and 19 ended strict. Of 21 that ever reached strict, 19 had 20 further ticks available: 18/19 maintained strict throughout that follow-up. The follow-up and end-of-episode tests are distinct. Strict and tolerant overlapped on exactly 19; nine of these had extra close segments, none a confirmed regrasp or light brush. An extra close is not itself a successful regrasp.
* **Dual:** Of 80 assignments, 62 reached a grasp on at least one target, 26 ended with one locally completed component and none with both. No pair of constituent single-goal runs both passed strictly from the same start. The zero dual result **cannot isolate composition failure** when the positive single-component control has zero opportunities.
* **Exploratory:** Of 160 single requests, the final supported placements were requested 19, different object only 16, different receiver only 9, both different 8, multiple 0 and none 108. We added this breakdown after the pilot. Excluding its object pair across all four cells leaves 144 requests with counts 14, 12, 9, 8, 0 and 101. These are placements, not the policy's hidden intent.
* **Time:** 89,600 ticks (280 single, 560 dual), 8,960 native 10-tick block requests, 4,480 s of simulated time at 20 Hz. Summed per-episode wall time was 7,730.155 s, **including** 6,134.719 s blocked on policy calls. Parallel makespan, wall minus simulated time and policy wait are not interchangeable. Lockstep, not deployment Pace.
