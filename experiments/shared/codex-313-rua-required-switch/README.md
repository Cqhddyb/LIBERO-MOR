# Did the agent have to change its mind? / 两次都成功，真的用到了反馈吗？

[Registration](../2026-12-30-codex-313-rua-required-switch.md) · [Portable reader](../../../scripts/vla_diag_rua_switch_test.py) · [Results](transfer.json) · [Independent check](audit313.py) · [Tests](test_switch313.py)

**同一句指令，第一次放对就应该等，放错就应该救。** 但要先证明这两种选择在当前技能和预算下确实有区别。固定第二件物品应去的位置后，只有 44 对必须在两个起点采取相反的第一步，才能都严格完成。两种在线接口都是 0/44，即使它们在这 44 对的第二步去向都答对了。具名技能的 63 对严格双过全部来自不必这样切换的情形：一律重试就能双过。这 63 对仍是任务成功，但不能作为识别错误、选择性纠错的证据。

## What the test asks

Consider one instruction and two first attempts. On one attempt A is already in the requested bin; on the other A is in the wrong bin. At the first hand-back the participant sees RGB and text, **not** these labels. The evaluator separately has [equal-budget, replayed physical controls](../codex-293-rua-split-repair/README.md) for waiting and retrying from each prefix. Fix the route for object B to the **requested** destination in these controls.

| First placement | Wait then send B as requested | Retry then send B as requested |
|---|---|---|
| Already correct | Must pass | Must fail |
| Wrong bin | Must fail | Must pass |

Only this pattern qualifies as `must_switch`. The same test can hold the images fixed and reverse the user instruction. Membership is computed without the participant's answers or performance. What counts as a pass is evaluated separately for strict joint placement, transport-witnessed completion and low impact. A different skill, budget or endpoint may give a different eligible set.

Count whether the participant **waited on the correct placement**, **retried on the wrong one**, did both, chose both second destinations correctly, and actually completed both paths. The last column of a text report (`full`) requires all three: both first choices, both routes and both completions. An invalid reply is not a wait and does not remove the pair. No qualifying pair means `null`, not zero. The other pairs still contribute to the original task rates.

## Results on the two live interfaces

Same 146 transfer resets × two dispatches × two user goals as the [paired audit](../codex-311-rua-live-interface-pairs/README.md). There are 292 pairs **per axis**, not 584 independent tasks. For the first question [boolean](../codex-300-rua-live-split/README.md) always waited; [named](../codex-309-rua-named-skills/README.md) always retried. Each had one tie on the second question. The counts below are not additional rollouts.

| Fixed instruction, both dispatches | All pairs | Boolean strict on both | Named strict on both |
|---|---:|---:|---:|
| First placement unresolved | 2 | 0 | 0 |
| States not opposite | 0 | 0 | 0 |
| At least one side has no demonstrated path at requested B | 183 | 0 | 0 |
| Both feasible without the required wait–retry pattern | 63 | 0 | 63 |
| Must wait on one and retry on the other | 44 | 0 | 0 |
| **Total** | **292** | **0** | **63** |

| Fixed input | Endpoint | Must switch / 292 | Both first choices correct, boolean / named (counts) | Both B routes correct, boolean / named (counts) |
|---|---|---:|---:|---:|
| Instruction | Strict | 44 | 0 / 0 | 44 / 44 |
| Instruction | Witnessed | 107 | 0 / 0 | 107 / 107 |
| Instruction | Low impact | 44 | 0 / 0 | 44 / 44 |
| Images | Strict | 111 | 0 / 0 | 111 / 110 |
| Images | Witnessed | 111 | 0 / 0 | 111 / 110 |
| Images | Low impact | 110 | 0 / 0 | 110 / 109 |

For example, 107 same-instruction pairs had demonstrated paths with transport evidence on both sides, all requiring the switch. For strict placement, only 44 of the 107 feasible pairs required this behavior. Over all 584 single positions, **163** permitted either first choice for strict placement but **none** permitted either for a witnessed finish. A failed retry can leave an already-solved placement intact. This is why an endpoint and evidence for a commanded move answer different questions.

This is an exploratory diagnostic designed after seeing the live totals, not evidence of a causal effect of an interface, visual understanding, architecture or training. No demonstrated path means neither **tested** continuation passed at the requested B route. It does not mean physical impossibility. A correct second route need not mean correct execution. Do not replace what the agent actually did with what the control did.

## Reproduce or test your own supervisor

Python 3.10+ standard library, from the repository root:

```sh
python -B -I -S experiments/shared/codex-313-rua-required-switch/audit313.py verify
python -B -I -S -m unittest discover -s experiments/shared/codex-313-rua-required-switch
```

The first command verifies both original live archives, matches every measured path and reconstructs the opportunity sets independently from recorded tick events and arm order. Expected report digest `641e020a53e3cedd9e6c8be1fd64f5a3ac4edd5d609fc44f4689433aaa700c65`; control digest shared by both interfaces `cf68021f515745ec87e0539dd001bdb0b0450687b17fe97b033297969913cc50`.

For a new [301](../codex-301-rua-live-entry/README.md) or [305](../codex-305-rua-live-camera/README.md) run, keep the original plan digest at freeze and finish the full host and worker audits. Do not reveal the control outcomes to the participant. Use the complete canonical ledger, not a card or an interrupted panel:

```sh
python -B -I -S scripts/vla_diag_rua_switch_test.py --ledger "$OUT/ledger.json" --plan "$PLAN" --text
```

Omit `--text` for all strata, denominators, control digest and conditional rates. Check [the timing and hand-back card](../codex-312-rua-live-card/README.md) separately. Use a single host profile for a new comparison. This reader targets the controlled two-object skill task, not arbitrary free-form action spaces.
