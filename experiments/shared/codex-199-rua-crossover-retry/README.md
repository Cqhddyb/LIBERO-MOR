# Would changing the controller help more than trying again?

[Registration and execution log](../2026-12-28-codex-199-rua-crossover-retry.md) · [Roster](plan.json) · [Card](card.json) · [Physical host](../../../scripts/vla_diag_rua_reoffer.py) · [Standalone scorer](../../../scripts/vla_diag_rua_crossover.py)

**Switching controllers ended strict on 27/46 returns; retrying with the original controller ended strict on 20/46.** Both rules allocate exactly 23 retries to each controller, consuming 1,196 new calls per rule. They differ in *which states* each controller receives. Counts below describe measured alternatives, not a supervisor or an autonomous success rate.

## The selection matters

The [original panel](../codex-192-rua-learned-return-check/README.md) deliberately chose tasks where one worker clearly succeeded and the other clearly failed. In particular, on every initially failed return, the other controller had already succeeded **from reset**, not necessarily from this state. This enriches for complementarity. It is not a random sample or evidence that switching generally beats retrying. The previous [device exclusion](../codex-197-rua-reoffer-at-return/README.md) still removes both returns of pair 21. There is no full 48-state score. The remaining **23 paired requests, 22 starts, 46 returns** were registered before the new run. The origin-balanced subset is not additional data.

| Rule for the remaining 280 ticks | Strict | Gained vs HOLD | Lost vs HOLD | Successful where arms differ (11) | Skill calls |
|---|---:|---:|---:|---:|---:|
| HOLD | 22 | 0 | 0 | 5 | 0 |
| SAME | 20 | 2 | 4 | 3 | 1,196 |
| SWITCH | 27 | 6 | 1 | 10 | 1,196 |
| Always TBD-VLA | 23 | 3 | 2 | 6 | 1,104 |
| Always MolmoAct2 | 24 | 5 | 3 | 7 | 1,288 |

The first controller succeeded on 23 returns. On those states HOLD / SAME / SWITCH finished at **22 / 18 / 21**. On the 23 initial failures they finished at **0 / 2 / 6**. Switching after a TBD-VLA failure rescued 5/15, after a MolmoAct2 failure 1/8. The 32 returns in the origin-balanced subset gave 15 / 15 / 21. Adding direct receiver support to strict left every verdict unchanged here.

| Strict outcome in order HOLD, SAME, SWITCH | 000 | 001 | 010 | 011 | 100 | 101 | 110 | 111 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Returns | 18 | 4 | 0 | 2 | 0 | 4 | 1 | 17 |

Seventeen states succeed with any action and 18 fail with all three. Of 11 disagreements, four require switching; in one, switching is the only losing choice. A selector with advance knowledge of these outcomes can achieve **28/46**, just one above always switching. More than one decision can be correct. On the 18 all-failure states, a different selector using these actions cannot repair the outcome.

## What stayed fixed

* The existing 46 holds and 46 MolmoAct2 continuations were read only. All **46** new TBD-VLA continuations, including both pilots, passed device boundary checks and independent CPU replay. We matched the original 280 commands, state stream, last state, two supervisor images and **the first native policy request bytes** across both retries. Later inputs evolve with each action. Policies see the original task, current front and wrist RGB and proprioception, not labels. The policy resets once, the physical world does not reset at return.
* The common lockstep horizon is 560 ticks at 20 Hz with a 180 s guard. HOLD preserves gripper sign and sends zero arm increments. MolmoAct2 runs 28 ten-tick blocks. TBD-VLA runs 23 twelve-tick blocks plus four ticks of its 24th response. The private replay checks the full final response, but its unused eight actions never reach the world. Strict means the requested predicate and no monitored finger contact throughout the final ten ticks. This is the Atlas endpoint, not the frozen Core metric.
* Across 46 runs per retry controller, TBD-VLA used **746.152 s** of host wall time including **283.541 s** waiting; MolmoAct2 used **1,346.125 s** including **887.667 s** waiting. Each total covers 1,288 simulated seconds including prefix replay, not original inference. The 44 online holds took **437.558 s**; two older CPU holds have no comparable online clock. There is no supervisor time here. Equal calls do not imply equal latency. The comparison does not isolate architecture, training data or intrinsic control rate.

## Recount or supply your own measured branches

Run from the repository root with Python 3.10+, NumPy and Pillow. Use a new folder. The last two commands require only Python's standard library. These checks do not regenerate private images or actions.

```sh
D=experiments/shared/codex-199-rua-crossover-retry
python "$D/card199.py" --export crossover
python -m unittest discover -s "$D"
V=scripts/vla_diag_rua_crossover.py
python -I -S "$V" freeze crossover
python -I -S "$V" score crossover --pin 000b878a920d4438bba5bd382486bab6be00a090f56568bf3f3455b2f96bf49b
```

Use the exported `plan.json` and `branches.json` as examples. For your own run freeze the plan **before** execution. Each return has a unique `parent` motion receipt, source `a` or `b`, matched prefix, first input digest and three distinct tickets (`hold`, `a`, `b`). Here `a` is TBD-VLA and `b` is MolmoAct2. Bind checkpoint/adapter/seed in each profile and specify its native chunk. This track requires identical first request bytes, one common 20 Hz clock, complete evidence and a fresh retry policy. Do not substitute a different modality contract. Each independent judge record gives its own receipt, ten placement digits (predicate bit 1, support bit 2), monitored contact flag and calls. `--choices FILE` takes a JSON map from parent to `hold`, `same` or `switch`. The uniform expectation permutes the same counts of the three concrete actions over states; it is not a significance test. The scorer checks consistency, not the authenticity of your simulation.
