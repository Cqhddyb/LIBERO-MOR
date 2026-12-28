# Is the supervisor choosing the right time to retry?

[Registration](../2026-12-29-codex-232-rua-conditioned-delegation.md) · [Question plan](plan.json) · [Sealed 2B decisions](actions.json) · [Existing 8B decisions](../codex-200-rua-three-way-delegation/actions.json) · [Physical forks](../codex-199-rua-crossover-retry/README.md) · [Routing card](card.json) · [Standalone scorer](../../../scripts/vla_diag_rua_conditioned.py)

**A policy that switched every time reached 27/46. That score contains no evidence that it knew when to switch.** With SWITCH listed first, Qwen3-VL-2B-Instruct chose it at every hand-back. With HOLD listed first, it held at every hand-back. Each of these two rules also applied to all 13 gray controls for its menu. A single menu can reverse the apparent ordering of the two supervisors.

## Same instruction, same two images, same 280 remaining ticks

Each supervisor saw a separate hand-back from each of two learned controllers. A HOLD preserves the last gripper command with zero arm increments. SAME delegates to a fresh instance of the original controller. SWITCH delegates to the other controller. There was no world reset. Only the final list of response words rotated. The controller identities, success labels, prior history, other return and continuation results were not inputs.

| First listed | Supervisor | Hold / same / switch | Calls to retry skills | Strict / 46 | Gains / losses vs hold | Fixed mix: min / mean / max |
|---|---|---:|---:|---:|---:|---:|
| HOLD | 2B | 46 / 0 / 0 | 0 | 22 | 0 / 0 | 22 / 22 / 22 |
| HOLD | 8B | 23 / 5 / 18 | 604 | 23 | 3 / 2 | 18 / 24.26 / 28 |
| SAME | 2B | 45 / 1 / 0 | 24 | 22 | 0 / 0 | 21 / 22.04 / 23 |
| SAME | 8B | 27 / 2 / 17 | 504 | 24 | 3 / 1 | 19 / 24.30 / 28 |
| SWITCH | 2B | 0 / 0 / 46 | 1,196 | 27 | 6 / 1 | 27 / 27 / 27 |
| SWITCH | 8B | 19 / 6 / 21 | 724 | 25 | 4 / 1 | 17 / 24.43 / 28 |

* **Decision stability:** 0/46 states had the same action across all three orders for 2B, versus 35/46 for 8B. Do not choose an order after scoring. A gray response is a control, not a physical trial. The behavior does not identify an architectural cause.
* **Paired effects:** the two supervisors selected different actions on 23, 20 and 25 returns, but only 5, 4 and 4 strict outcomes differed. In SWITCH-first, 24 succeeded for both, three only for 2B, one only for 8B, and 18 for neither. The origin-balanced 32-return subset gave 15/15/21 successes for 2B and 17/17/19 for 8B across the three menus. It is not an extra panel.
* **Why condition on the returning controller?** Consider the 8B HOLD-first result. Randomly reallocating all 46 concrete actions gives the [earlier global mean](../codex-200-rua-three-way-delegation/README.md) of 22.78. Keeping the action counts fixed **separately within each source** gives 24.26. The same observed 23 is just above one reference and below the other. The first comparison includes how often each source gets each retry; the second asks which states get them within that source. Neither is a test of statistical significance.
* **Scope:** [deliberately opposite first outcomes](../codex-192-rua-learned-return-check/README.md), one [excluded pair](../codex-197-rua-reoffer-at-return/README.md), 23 remaining pairs from 22 starts. Only 11 of 46 states could change strict outcome with this action set. Strict requires the requested predicate and no monitored finger contact throughout the final ten ticks. Adding direct support changed no verdict. No aggregate over all 48 returns or inference about natural deployment frequencies.
* **Timing:** 177 new 2B calls (138 real and 39 unique gray), 134.405 s inside the worker, 162.188 s waiting on the host including startup and checks. The 177 8B replies are reused. All replies were legal. Each model used its own pinned CPU environment. The selected retries above cost 24 calls to TBD-VLA or 28 to MolmoAct2 each. These are not additional calls made in this experiment. Fixed mix is per row, **not** a claim of equal calls across rows. The 20 Hz lockstep continuations were measured separately. No new physical runs, online agent score or deployment timing.

## Recount or score another worker

From the root with Python 3.10+, NumPy and Pillow; choose a new export directory. The independent enumeration and the last command use only the standard library. No model, private images, network or simulator are needed for public verification.

```sh
D=experiments/shared/codex-232-rua-conditioned-delegation
python "$D/exam232.py" --answers
python "$D/card232.py" --export routing-example
python -I -S "$D/independent232.py"
python -m unittest discover -s "$D"
python -I -S scripts/vla_diag_rua_conditioned.py routing-example \
  --pin 000b878a920d4438bba5bd382486bab6be00a090f56568bf3f3455b2f96bf49b \
  --choices routing-example/8b/hold_first.json
```

For your own worker, [register the three branches](../codex-199-rua-crossover-retry/README.md#recount-or-supply-your-own-measured-branches) and [collect the choice maps](../codex-200-rua-three-way-delegation/README.md#evaluate-your-own-supervisor) separately. Substitute your directory, saved plan pin and choice map in the last command. Require complete measured branches at every hand-back and both source policies. Missing or illegal real choices withhold the menu, not individual losses. Never send outcomes or the export directory to the worker. These checks verify consistency, not checkpoint or simulator authenticity.

The scorer resolves relative actions to HOLD, controller A and controller B. Within each source, it counts assignments to **labelled returns** by success count with a dynamic program. The two histograms are convolved. Each group must have the expected multinomial mass and the same mean as the analytic marginal calculation. [Independent verification](independent232.py) enumerates choices only on the sensitive states and counts assignments to all other states combinatorially. `maximum` assumes advance knowledge of the measured alternatives under that row's exact mix; `shortfall` is the difference to it. A zero shortfall with only one allocation is not evidence of selective routing.
