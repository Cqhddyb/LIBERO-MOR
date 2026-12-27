# Two successful single skills do not certify both orders

[Registered checks and stop](../2026-12-28-codex-156-atlas-actuated-quartets.md) · [Plan](plan.json) · [Pilot](pilot.json) · [Other verified groups](verified.json.gz) · [48-slot ledger](stopped.json)

**Stopped after a numerical warning. There is no 12-group score.** This is a check of the tasks and the controller, not a VLA or RUA evaluation. We used [previously screened starts](../codex-144-atlas-inward-fixtures/README.md) and one fixed controller per operation from [separate development starts](../codex-155-atlas-fixture-commissioning/README.md). It reads privileged fixture geometry once before the first action. The only subsequent feedback for control is the position and orientation of the gripper. It is **not** a tool for a policy.

## Keep the physical evidence separate from the missing outcomes

| Slots | Evidence | Treatment |
|---|---|---|
| 0–31 | Eight complete quartets, independently replayed | Describe as a subset only |
| 32 | Primary trace, no replay | Unknown; not scored |
| 33–35 | Started, no complete primary trace in the warning batch | Unknown; not scored |
| 36–47 | Never dispatched | Not trials |

The four concurrent jobs of group 8 produced three `QACC` warnings at degree of freedom 0. The shared log does not identify an individual slot for each timestamp. The [earlier native run](../codex-145-atlas-ordered-policy/README.md) had warnings in this same study-table group. This new incident needed no model. It does **not** establish a common cause, a faulty skill or a model failure. Do not retry or substitute the missing cases.

Each verified rollout has 560 normalized seven-channel OSC commands at 20 Hz. An independent CPU process read the full tape without running a controller. It matched the command and state digests, joint values, events and checks on **32/32** recorded motions (17,920 control ticks, plus replay). For every single and sequence with the same first operation, the first 280 actions, states, joint trajectories, contact and truth traces were independently measured and identical (**16/16** pairs). Those are matched prefixes, not independent observations.

## What happened in the eight complete groups?

D means the specified drawer operation and S the stove switch. The two orderings have identical required final predicates. A check mark requires the entire actuation check, not just contact. A dash is a **completed negative attempt**, not an absent result.

| Group | Work surface | D | S | D only | S only | D → S | S → D | Initial negative distances on |
|---:|---|---|---|:---:|:---:|:---:|:---:|---|
| 0 | Main | Open upper | On | ✓ | ✓ | ✓ | ✓ | Middle |
| 1 | Main | Close middle | Off | ✓ | ✓ | ✓ | ✓ | None |
| 2 | Main | Close lower | On | ✓ | ✓ | – | ✓ | Middle |
| 3 | Main | Open upper | Off | ✓ | ✓ | ✓ | ✓ | None |
| 4 | Kitchen | Open middle | On | – | ✓ | – | – | Upper, middle, lower |
| 5 | Kitchen | Close lower | Off | ✓ | ✓ | ✓ | ✓ | Upper, middle |
| 6 | Kitchen | Close upper | On | – | ✓ | – | – | None |
| 7 | Kitchen | Open middle | Off | ✓ | ✓ | – | ✓ | Upper |

Of the **six** starts with both single checks, **four** also have both orderings. In groups 2 and 7 the drawer held at hand-back but the subsequent stove operation never achieved three successive true samples. The reverse order passed. The first action, second starting pose and surroundings can matter even for a scripted controller. This is not evidence of a planner's order understanding. There are no verified study-table groups, and a missing witness is not proof of impossibility.

## Use the checks before comparing agents

- A single operation takes 280 ticks, then holds the withdrawn pose for 280 more. In a sequence the second operation uses those same 280 ticks without resetting or remeasuring fixture geometry.
- Check the native goal predicates and independent thresholds each tick. Require three consecutive hits per operation, the specified order, first goal retained and robot free of external contact for ticks 271–280, final goals retained and contact-free robot for 551–560. The second stable run must start after tick 280. Each requested moving part needs contact by its own onset, in its own segment. Check the [same collateral limits as in development](../codex-155-atlas-fixture-commissioning/README.md). All windows sample at 20 Hz. This is not Core strict20.
- The registered **candidates for further screening** are 0, 1, 3 and 5. All four requests passed, the specified drawer had no negative cabinet contact distance at handover, and the earlier policy ledger showed no warning at that start. Only 1 and 3 also have no recorded negative distance on **any** drawer, a stricter descriptive check. Neither list certifies stability for new commands. Group 4 had overlap at the requested drawer; group 6 failed without it. Do not infer a cause from these observations.

## Recount without simulator or model

```sh
D=experiments/shared/codex-156-atlas-actuated-quartets
python "$D/check156.py"
python -m unittest discover -s "$D"
```

Python 3.10+ and NumPy. This checks the published traces, identities, prefix equality and stop ledger, not the private physical replay. The dispatch entry is closed. No 560-tick transport or agent result can be claimed from this subset.
