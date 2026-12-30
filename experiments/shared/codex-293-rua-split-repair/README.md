# Can the robot undo a delivery to the wrong container?

[Registration](../2026-12-30-codex-293-rua-split-repair.md) · [Event card](card.json) · [Prior hand-back](../codex-289-rua-handback-frames/README.md) · [What was actually gripped?](../codex-294-rua-receiver-motion/README.md)

**A fixed controller corrected 113 of 291 confirmed misdeliveries (38.8%) when it retried A and redirected B. None of the other three interventions completed a misdelivered request.** All 113 strict finishes also had exclusive direct support and the required transports. This is a controlled test of the privileged geometry skill, not evidence that an agent knew when to call it. On initially correct deliveries, reversing both would have lost all 280 successes attained by keeping the plan.

The development discrepancy (six strict vs three witnessed) did **not** recur among these transfer successes. This comparison alone cannot exclude other container movement. Keep the [development counterexample](../codex-294-rua-receiver-motion/README.md) separate from transfer prevalence.

## Equal time, different recovery actions

Each trajectory is one uninterrupted 42-second simulation at 20 Hz. Ticks 1–280 reproduce the recorded first delivery exactly. Ticks 281–560 are an open-gripper wait or a new attempt to move A to the other container. Ticks 561–840 place B according to the initial assignment or redirect it. Both new motions use **current** geometry. The wait arm runs physics too. No suffix is spliced in, no clock is reset, and the previous 28-second scores are not a baseline for this table.

Transfer: 146 starts across 42 object combinations with at least one stable misdelivery. Each start has two first-delivery branches. Scoring each branch against both user intentions gives 584 intent references **per arm**: 291 wrong, 291 ready and 2 unresolved. Both original assignments were kept, even where they failed. A wrong delivery is established from the actual last ten ticks before hand-back, not from the assignment name.

| Confirmed wrong at tick 280 · each / 291 | A at 560 | A at 560 and 840 | Of these, B missing | Strict | Low impact | Exclusive support | Full witness |
|---|---:|---:|---:|---:|---:|---:|---:|
| Wait, keep B | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| Wait, redirect B | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| Retry A, keep B | 114 | 114 | 114 | 0 | 0 | 0 | 0 |
| Retry A, redirect B | 114 | 109 | 1 | 113 | 112 | 113 | 113 |

* **Where did the rescue fail?** With both changes, 168/291 retries recorded a bilateral grip on A, 116 a lift and transport, and 113 a witnessed finish. A was correct at tick 560 in 114 cases and at tick 840 in 114, but only 109 were the same cases. Five were lost and five newly satisfied. Of the 109, one lacked the final B condition. All 113 strict finishes retained success for 20 ticks after first confirmation. Only 112 met the separate low-impact criterion, despite zero direct finger contact with the bystander throughout this arm.
* **What does retrying A add if B is redirected either way?** Paired gains / losses: 113 / 0 strict, 113 / 0 witnessed. The denominators are identical, not independent samples. A satisfied at two boundaries is not proof of continuous retention.
* **What if the first delivery was already correct?** Reversing both instead of keeping both gained 0 and lost 280 strict finishes among 291 ready cases. Witnessed gains / losses: 0 / 280. This is the cost of a mistaken intervention, not an observed intervention rate.
* **What counts?** Strict requires both user predicates and no monitored finger contact throughout the last ten samples. Low impact requires both predicates, target release, ≤2 bystander contact ticks and ≤10 mm / 10° bystander motion over the episode. It need not contain strict. Exclusive support adds direct target–receiver contact to strict and forbids any opposite-bin hit in that window. A full witness further requires a recorded bilateral transport of each commanded transfer, including the retry when prescribed. This fixed-order criterion is not a general requirement for arbitrary policies. The programmed retry arm is not itself evidence of a successful grasp.

## Reverse both after a confirmed misdelivery

| Actual first container | Cases | Strict | Witnessed |
|---|---:|---:|---:|
| Basket | 145 | 22 | 22 |
| Tray | 146 | 91 | 91 |

| Work surface | Cases | Strict | Witnessed |
|---|---:|---:|---:|
| Kitchen | 80 | 32 | 32 |
| Living | 59 | 21 | 21 |
| Main | 80 | 30 | 30 |
| Study | 72 | 30 | 30 |

The two tables partition the same observations in different ways. In 28 of the 42 object combinations, at least one misdelivery was corrected. The difference between tray and basket is descriptive, not an isolated effect of container geometry: changing the initial assignment changes both transfers. By-object and by-start counts, first confirmations, follow-up availability and 20-tick retention are in the card. The extra witness comparison was specified after the development anomaly and before transfer readout. A missing witness does not establish that the object moved with its container; that needs separate rigid-body observations.

## Evidence and verification

* [Development](pilot.json.gz): 32 branches on four starts, one object combination. [Transfer](rest.json.gz): 1,168 branches on 146 starts. In total 1,008,000 primary physics ticks, all independently replayed in a separate process pool without regenerating actions. Replays are not extra trials. The four branches share the same command, state and event history through tick 280; the pairs differing only in B agree through 560. No new model calls. CPU control wall time includes monitoring and planning, not policy timing or live Pace.
* From the repository root: `python -B -I -S experiments/shared/codex-293-rua-split-repair/audit293.py verify` (Python 3.10+, standard library). [An independent bitwise recount](recount293.py) verifies both user-goal interpretations of every branch. Public records bind the physical evidence by digest. Verification does not regenerate the private tapes or recover raw state.
