# What if the right recovery goes to the wrong robot?

[Registration](../2026-12-28-codex-228-rua-crossed-physical.md) · [Pair keys](plan.json) · [Development](development.json) · [Transfer](transfer.json) · [Portable scorer](../../../scripts/vla_diag_rua_crossed.py)

**Direct-control time stays fixed, yet five and seventeen previously successful releases are lost in the crossed-choice control.** At tick 240 one robot has released an object normally while the other has just experienced an interrupted release. Send each robot the other one's recovery choice. Evaluate the chosen maneuver on **the receiving robot’s own recorded physical branch**, not the sender’s endpoint.

This is an exploratory reanalysis of existing branches, motivated by the [out-of-order callback test](../codex-227-rua-reply-routing/README.md). We had seen the previous results. It is neither an observed routing incident nor a new agent trial. We deliberately swap replies within every matched pair, not at an estimated network error rate.

| Transfer panel | Pairs with different actions | Normal strict, original → crossed | Blocked strict, original → crossed | Strict across both arms | Pairs strict on both arms | Direct ticks in each assignment |
|---|---:|---:|---:|---:|---:|---:|
| Living room | 6/16 | 10 → 10 /16 | 5 → 0 /16 | 15 → 10 /32 | 5 → 0 /16 | 120 |
| Kitchen and study | 17/32 | 28 → 28 /32 | 17 → 0 /32 | 45 → 28 /64 | 17 → 0 /32 | 340 |

* `RETRY` spends 20 ticks opening in place, then delegates a 20-tick retreat. `RETRACT` delegates all 40 ticks. In the two original panels all six and seventeen direct interventions went to blocked instances. Crossing them moved those interventions to normal releases without changing the total number of either action. Equal choices stay equal, unlike a control that inverts every choice.
* The losses were all on the blocked side, with no gains. Not every changed action costs a success: the six differing living-room pairs include one outside the ten verified recovery opportunities. Within eligible pairs, strict on both sides changed from 5/10 to 0/10 and 17/28 to 0/28. Eligibility comes from the original route, prefix and contacts, not the outcome. Never add these subsets to the scheduled counts.
* Tolerant counts matched the strict transitions. `other_run3` stayed the same on each request (12/32 and 8/64). A `gain` in that field means **more** contact, not an improvement. Development is separate: 6 → 5 of 8 and 14 → 8 of 16 strict, with 60 and 120 direct ticks respectively.

## What makes this a physical comparison?

For [living](../codex-131-rua-living-hybrid/README.md), the [complete action tree](../codex-135-rua-physical-action-tree/README.md) stores both precise endings for each executed pickup, receiver and disturbance. For [kitchen and study](../codex-176-rua-tray-hybrid/README.md), the [two-action ledger](../codex-179-rua-tray-recoverability/README.md) includes the original, complementary and rejudged branches. The evaluator verifies the factual outcome against its source, checks both alternatives at identical 140/220/240 command and state prefixes, the requested prefix, intervention, grip history and contact at hand-back, then scores the **current user goal**. It does not change the workspace, selected object, receiver, earlier actions or 280-tick budget.

The original supervisor's final declaration and latency are not available for an alternative path. We do not infer them from the original path. These are 16 and 32 pairs on previously measured layouts, not new tasks, independent rooms, simulated network delays or alternate online policy runs.

## Recount or use your own pairs

From the repository root, Python 3.10+. The independent reconstruction and portable scorer need only the standard library. Recounting the full upstream experiments also needs NumPy and Pillow. No weights, renderer or network.

```sh
D=experiments/shared/codex-228-rua-crossed-physical
python -I -S "$D/independent228.py" development
python -I -S "$D/independent228.py" transfer
python "$D/cross228.py" transfer --out new-pairs
python -I -S scripts/vla_diag_rua_crossed.py new-pairs/living.json
python -I -S scripts/vla_diag_rua_crossed.py new-pairs/tray.json
python -m unittest discover -s "$D"
python scripts/vla_diag_rua_audit.py --fairness
```

Use a new directory. The export uses [the same schema as 179](../codex-179-rua-tray-recoverability/README.md#use-the-check). For a new benchmark run, independently freeze `registered` before collecting outcomes. Supply `pairs` in that order, with both verified continuations and the observed choice at **each** hand-back. `direct` means `RETRY`, `delegate` means `RETRACT`. Only use this control when each action is valid at either return, both outcomes have been physically measured and the accepted choices are known. Missing judgments, invalid choices and changed ordering are not scored. Do not treat a missing branch as a failure. The portable projection counts events but cannot verify your private tapes or the provenance of your roster. Use the full recount as a reference for that verification.
