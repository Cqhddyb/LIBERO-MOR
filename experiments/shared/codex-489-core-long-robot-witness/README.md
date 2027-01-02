# Long changed requests: proof by robot motion, not goal fixtures

[Protocol and all revisions](../2027-01-02-codex-489-core-long-robot-witness.md) · [Model pairs](../codex-486-core-request-transfer/README.md) · [Goal controls](../codex-487-core-long-request-controls/README.md) · [Independent recount](check489.py)

**The question is existential at each start.** In the earlier Core pairs, nine language consumers had no strict completions of either changed request (45 attempts per request). Placing objects by hand at the requested endpoint only checked the judge. Here an organizer with privileged geometry must actually drive the simulated arm from the original start, using only normalized 7-D OSC and gripper actions. No direct writes to objects, door, state or forces after handover. This is not a submitted policy, a ranking, a timing result, or evidence of why a model failed. These two cases were selected after looking at failures.

## From first contact to a valid finish

Steps below are one-based; the horizon is 520 steps at 20 Hz after the original ten settling steps. We use the original seed, source state, handover, current goal, contact monitor and Core scorer. **Strict** requires the entire conjunction and no monitored finger contact for the last ten steps. **Relaxed** allows contact only with the designated receivers. `strict20` checks the next twenty steps after the first strict streak, not the final twenty steps. It is unavailable when fewer than twenty remain. These rules are not modified by any posture annotations.

- **Two plates.** Yellow-and-white mug → left plate; white mug → right plate. [Development](plates1-dev.json) 1/1 and [unchanged path on other starts](plates1-test.json) 4/4 strict. Both mugs had at least three successive bilateral contacts, rose at least 35 mm above their handover height while gripped and ended upright. Both assignments first held together at 457. First strict at 466 or 467; all five passed the 20-step follow-up. At start 0, the first mug was correctly placed at 212–213, briefly lost its goal at 214, then recovered. A first hit is not a stable hand-back.
- **Microwave.** White mug, not the yellow-and-white one, into the oven and shut the door. All revisions below were made only on start 0. Do not count them as additional independent starts. The first four failures are part of the public record.

| Development on the same start | White inside (steps) | Closed (steps) | Both | Final strict | White / other cup upright at end |
|---|---:|---:|---:|---|---|
| [Straight approach](oven1-dev.json) | 0 | 0 | 0 | No | Yes / Yes |
| [Tilted entry](oven2-dev.json) | 46 | 35 | 0 | No | No / No |
| [Rim support](oven3-dev.json) | 67 | 0 | 0 | No | No / No |
| [Open-jaw exit](oven4-dev.json) | 263 | 0 | 0 | No | Yes / No |
| [Hinge-side clearance](oven5-dev.json) | 290 | 35 | 35 | Yes | Yes / Yes |

**Frozen transfer.** The last program, without further tuning, gave a full strict pass on [each of the remaining four starts](oven5-test.json). Across its five starts, the cup first entered at 229–231, the door closed at 486, the allowed receiver was still touched until 495 or 496, the first relaxed window ended at 495, and the first strict window at 505 or 506. The cup ended upright; the bystander remained within 30° of up. All five have only 14–15 further steps, so **none has a measured `strict20`**. No extra steps were appended.

Together: ten different handovers with a full path, **eight of them tested after controller freeze**. Including all four earlier development failures there are 14 distinct executions and 7,280 steps plus the same number in separate replays. These counts are not a policy success rate.

**Two traps for a hybrid evaluator.** In the second path, the cup was inside on steps 237–282 and the door was closed on 486–520. Both skills could independently report that their subgoal happened. It would still be wrong to accept this episode. Also, no monitored fingers touched the other cup, but its axis was more than 30° from up for the final 288 steps. A finger-contact statistic cannot certify an undisturbed scene. The posture flag is a diagnostic for these initially upright cups only. It is not a collision detector, a damage label or evidence of which action caused a tilt.

## Recompute

```sh
D=experiments/shared/codex-489-core-long-robot-witness
python -B -I -S "$D/check489.py"
python -B -I -m unittest discover -s "$D"
```

The first command uses only Python 3.10+ and the checkout. The second uses NumPy for synthetic controller tests. The public files contain time intervals (both endpoints inclusive), scores and commitments. `events.atoms` is `[original1, original2, current1, current2]`; `contact` is two interval lists per monitored body, one per finger. `raised` is the threshold comparison on vertical gain, not proof of gripping. `upright` is axis deviation ≤30° from up. We also require the current and previous two frames to have both fingers on the same cup for `loaded35`. `loaded_then_subgoal_upright` describes the cup sequence only; for the oven, it says nothing about the door. A null bystander field on the plate task means the two tracked cups are both requested, not that the rest of the scene was untouched.

`robot489.py` separates organizer execution from the public recount. For each authorized attempt, a new CPU process replayed the applied actions alone, with identical handover, per-step state hashes, raw cup–finger collision counts, monitored contacts, posture events, original and changed predicates, goal scores and terminal state. The public checker verifies commitments, recomputes events using sets of steps and checks for repeated handover/action pairs; it does **not** rerun those private physics traces. No model evaluation is needed to run these checks.
