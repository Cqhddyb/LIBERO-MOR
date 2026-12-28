# What happens after hand-back if the robot just holds?

[Registration and interruptions](../2026-12-28-codex-201-rua-outcome-blind-holds.md) · [Assignment](plan.json) · [Audit](card201.py) · [Matched retries](../codex-202-rua-matched-retry/README.md)

One of four shared single-target instructions was assigned to each of 68 physical starts before joining trajectory outcomes. This is **not a new test set**: previous behavior on these starts was known. The assignment alternates the four targets across a deterministic within-workspace ordering. Each instruction has two independent first controllers (TBD-VLA and MolmoAct2), hence 136 scheduled returns. They share the initial scene and goal, not the state at hand-back.

At tick 280, replay the exact recorded prefix, check the state history and packet, and continue for 280 ticks with zero arm increments and the last gripper sign. Physics keeps running: this is neither stopping time nor resetting the robot. Use original identical branches once. When an earlier hold is missing the two views, only reconstruct the views. When a prior hold has two goals, judge its existing physical window against the designated component and retain the original ticket. No policy call is needed to hold.

## Inspect public evidence

```sh
D=experiments/shared/codex-201-rua-outcome-blind-holds
python "$D/card201.py"
python -m unittest discover -s "$D"
```

Python 3.10+, NumPy and Pillow; no simulator, GPU or private frames required. This checks public receipts and recounts events, not the underlying private images or dynamics. No published aggregate over 136 returns is possible. A failed exclusive-device check removes the **whole starting pair** from the sensitivity analysis. An already attempted branch is never issued again. A reserved, missing or uncertain ticket must not be counted as a failed action. A partial collection has neither a score nor a sensitivity estimate.

Strict placement requires the assigned target in place throughout the last ten samples and no monitored robot contact in that window. The stronger criterion also requires direct support throughout. A stratification label is not the physical verdict. Before and after are scored separately: report retained, lost, gained and neither. HOLD may preserve a success, lose it or allow a late settling event. Only comparison to an executed alternative from the **same** return can identify a gain over holding. None of these counts measures recognition or autonomous intervention by a planner.
