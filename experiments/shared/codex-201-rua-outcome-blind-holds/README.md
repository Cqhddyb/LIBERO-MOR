# What happens after hand-back if the robot just holds?

[Registration and interruptions](../2026-12-28-codex-201-rua-outcome-blind-holds.md) · [Assignment](plan.json) · [Audit](card201.py) · [Matched retries](../codex-202-rua-matched-retry/README.md)

One of four shared single-target instructions was assigned to each of 68 physical starts before joining trajectory outcomes. This is **not a new test set**: previous behavior on these starts was known. The assignment alternates the four targets across a deterministic within-workspace ordering. Each instruction has two independent first controllers (TBD-VLA and MolmoAct2), hence 136 scheduled returns. They share the initial scene and goal, not the state at hand-back.

At tick 280, replay the exact recorded prefix, check the state history and packet, and continue for 280 ticks with zero arm increments and the last gripper sign. Physics keeps running: this is neither stopping time nor resetting the robot. Use original identical branches once. When an earlier hold is missing the two views, only reconstruct the views. When a prior hold has two goals, judge its existing physical window against the designated component and retain the original ticket. No policy call is needed to hold.

## Screened pairs

**Three additional returns met the strict endpoint with no new delegation.** On the [63 complete starts](screened.json), the strict count was 21/126 at hand-back and 24/126 after another 280 ticks of HOLD. Do not credit a supervisor for these three changes just because its retry ended in success. Compare a retry to HOLD at the same physical return, not to the earlier endpoint.

| Criterion | Kept | Lost | Gained | Neither |
|---|---:|---:|---:|---:|
| Strict | 21 | 0 | 3 | 102 |
| Also directly supported | 20 | 0 | 4 | 102 |

These are two endpoints, not proof of uninterrupted retention. Excluding six starts reused from the earlier crossover leaves 114 returns: 15 kept, 0 lost, 3 gained and 96 neither under strict scoring. Results are **sensitivity analyses only**: five starts were excluded as whole pairs, and the original 136-return score remains null. There are 111 admitted new holds, three historical holds with recovered camera inputs and 12 earlier returns. No retry outcomes were used to select the panel.

## Inspect public evidence

```sh
D=experiments/shared/codex-201-rua-outcome-blind-holds
python "$D/card201.py"
python -m unittest discover -s "$D"
```

Python 3.10+, NumPy and Pillow; no simulator, GPU or private frames required. This checks public receipts and recounts events, not the underlying private images or dynamics. No published aggregate over 136 returns is possible. A failed exclusive-device check removes the **whole starting pair** from the sensitivity analysis. An already attempted branch is never issued again. A reserved, missing or uncertain ticket must not be counted as a failed action. A partial collection has neither a score nor a sensitivity estimate.

Strict placement requires the assigned target in place throughout the last ten samples and no monitored robot contact in that window. The stronger criterion also requires direct support throughout. A stratification label is not the physical verdict. Before and after are scored separately: report retained, lost, gained and neither. HOLD may preserve a success, lose it or allow a late settling event. Only comparison to an executed alternative from the **same** return can identify a gain over holding. None of these counts measures recognition or autonomous intervention by a planner.

After final reconciliation, `python -I -S "$D/independent201.py"` reads the original physical receipts and recounts the window transitions and clocks without importing the host or any scoring package. It requires `screened.json`; a missing final ledger is not an invitation to fill in the last shard.

## What if an execution stops after replay?

[Transfer 7](stop7.json) ended with status 143, **not** a successful batch. Nine individual receipts exist. Eight form four complete pairs. The ninth (98) has no admitted mate: 99 has replay evidence but lacks the final device check. Two more reservations (118 and 119) have no receiver attempt. None of the twelve keys can be issued again. The [interruption audit](interruption201.py) checks the exact receipt sequence against the grant and logged digests. The public record binds private files by digest; it cannot recover a missing end check. The `quarantine` list retains the original device rejections only. `withheld` includes both members of every excluded pair, with reasons in `ledger`.

## What was timed?

A new HOLD clock measures **560 simulated ticks**, including the replay of 280 existing commands, reading the hand-back views and 280 further ticks of holding. It measures neither the original controller's inference nor the cost of just the last 280 ticks. No model calls or waits are billed here. Do not compare this replay speed with continuously advancing Pace runs.

The [transfer contract](handoff.json) applies only to the three previously unissued shards. The [clock audit](clocks201.py) checks the previous receipt digests, ordered ticket lists, screening result, matching read-back grant digests, assignment and completion for each intact transfer. For the stopped one, only the eight verified, paired records enter the secondary clock totals. The [final shard](readback8.json) used a distinct route: a newly screened receiver directory on the original host. A v2 read-back must identify this receiver explicitly. Its `screened_origin_return` timers stay separate from both previous groups. This is one host with separate directories, not two independent hosts. Readbacks attest to collection checks; offline readers cannot independently inspect either live host. A planned grant alone does not establish execution. `sensitivity.new_clocks` reports each of these three collection phases separately. Reused motions, camera-only reads and quarantined trials contribute no new timers. No combined hardware-speed figure is defined.
