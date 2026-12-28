# Do opposite goals actually require different actions?

[Registration](../2026-12-28-codex-180-rua-tray-opposite-intents.md) · [Frozen entries](freeze.json) · [First receipt](pilot.json) · [Remaining receipts](remaining.json.gz) · [Card](card.json)

In the [previous control](../codex-179-rua-tray-recoverability/README.md), always opening again beat the actual agent on strict placement. A benchmark that rewards this alone cannot tell whether a planner would stop opening if the user wanted the robot to **keep** the package. Here we test the two physical outcomes before asking any new questions.

| Interrupted entries from the [live panel](../codex-176-rua-tray-hybrid/README.md) | Right object held | Opposite outcomes given hold | Complete visual pairs | Unpaired valid views |
|---|---:|---:|---:|---:|
| Development | 8/8 | 8/8 | 4 | 0 |
| Transfer | 28/32 | 28/28 | 12 | 4 |

Four transfer requests took the wrong route. They are not relabeled as opportunities with a different target. The 28 reached states are from eight transfer starts, **not** 28 independent scenes. In each, the two continuations share all 240 prefix ticks and use 40 more ticks. We checked both outcomes against both motions:

- **Place** uses the original strict verdict for the requested object and receiver. Opening in place and then retreating passed 28/28; retreating closed passed 0/28.
- **Keep and lift** requires a bilateral hold at tick 240. At *every* tick from 271 to 280 inclusive, the command must be closed, both fingers must contact the target, neither may touch another monitored object and the target centre must be at least 20 mm above its tick-240 height. The closed retreat passed 28/28, with minimum gains per window ranging from 47.53 to 152.22 mm. Opening passed 0/28.

Either constant choice satisfies 28/56 balanced requests and both goals on **0/28** states. The change is the whole last maneuver, not just a gripper sign. For a same-wording test across images, additionally match room, layout and receiver, require unique target support under placement and vary the held package. Six pairs per transfer room meet this condition. Four valid states lack a partner and remain in individual counts. No model was queried. This is a qualification of the test, **not** a new agent score.

## Recount

```sh
python experiments/shared/codex-180-rua-tray-opposite-intents/card180.py
python scripts/vla_diag_rua_audit.py --fairness
```

[Regrading](regrade180.py) used 72 existing trajectories (20,160 CPU replay ticks), not 72 new attempts. [The public check](bank180.py) reconstructs the entry list and original placement labels, binds both branches to the original evidence and checks all 720 new observations with the [shared physical rule](../../../scripts/vla_diag_rua_intent.py). It does not re-render private observations or re-execute actions.
