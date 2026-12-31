# Same RUA decisions, different motion interfaces

[Registration](../2026-12-31-codex-347-rua-final-command.md) · [Per-position results](card.json) · [Two CPU supervisors](../codex-330-rua-tabletop-paired-peers/README.md) · [Physical alternatives](../codex-325-rua-block-fidelity/README.md) · [Evaluator](../../../scripts/vla_diag_rua_final_command.py)

**不要拿不同动作接口各自的“必要切换率”直接排模型。** 末次答复后只把六个运动通道改为 255 档，两个上层的逐题严格成败都不变，但需要切换才能完成的题从 6 对减到 3 对。2B 从 1/6 变 1/3，8B 从 1/6 变 0/3。两者都没改变决策，变的是哪些题仍能检验反馈能力。

## What changed, and when?

The [four-reset pilot](../codex-322-rua-tabletop-participant/README.md) uses one bowl–mug pair on four tables. Each reset supplies two initial deliveries and two requested assignments. The supervisor observes the first delivery, waits or retries, receives the next view and chooses the mug destination. **Only after that final answer** do we vary the last 280 commands (steps 561–840), preserving the gripper and comparing the continuous command to 255 or 15 motion levels. This is not a joint-action or whole-body conversion.

For each of the 16 positions we keep each model's actual branch, even when it went to the wrong bin. We verify that its original commands, states, returns and verdict match that branch of the measured control bank. Both alternate interfaces must preserve the first 560 steps of the recorded path, including state, action, contact and goal histories. The measured alternatives come from separate physical executions and replays, **not new online model runs**. Earlier changes would alter observations before a later call, so the reader refuses them.

2B issued 11 final grants on 10 distinct paths. Three invalid first answers and two invalid second answers retain their early stops and remain unsuccessful in the 16. 8B issued all 16. These 27 final grants use 18 distinct paths across both supervisors; two goals can reuse a path. This is a post-hoc sensitivity check, not 96 new trials or an estimate of model-size effects.

| Last block | Strict 2B | Strict 8B | Both / 2B only / 8B only / neither | Gap, 8B minus 2B | Required switches passed, 2B / 8B |
|---|---:|---:|---:|---:|---:|
| Continuous | 4/16 | 9/16 | 3 / 1 / 6 / 6 | +31.25 pp | 1/6 · 1/6 |
| 255 levels | 4/16 | 9/16 | 3 / 1 / 6 / 6 | +31.25 pp | 1/3 · 0/3 |
| 15 levels | 4/16 | 7/16 | 3 / 1 / 4 / 8 | +18.75 pp | 1/4 · 0/4 |

At 15 levels 8B loses two previously successful placements, indices 12 and 13, with no gain. **Both come from the same reset.** The ranking does not reverse. The low-impact and witnessed terminal counts happen to agree here. Their switch denominators need not agree: for witnessed completion the opportunity counts are 4, 4 and 3 and each supervisor passes one under each interface.

### Why 1/6 versus 0/3 is misleading

For the same instruction under opposite first deliveries, use the requested mug destination and test both wait and retry. Count a switch as required only when waiting alone works on the correct start and retrying alone on the wrong start. A pass requires both correct decisions and physical completion on both. Determine that set from all measured branches **before** grading a participant.

- At 255 levels, three original opportunities remain, none enter and three exit. On the three common ones, 2B is 1/3 under both interfaces and 8B is 0/3 under both. Its original pass was removed, not turned into a new error.
- At 15 levels only two of the six remain, four exit and two enter. On the two common ones the same participants pass 1/2 and 0/2 respectively under either interface. A rate without its eligible cases hides that replacement.
- Report total strict success on all positions, movements in the opportunity set, then counts on the common opportunities. If none remain the conditional rate is undefined. Never replace the official denominator with the intersection.

## Reproduce or inspect your own participant

Python 3.10+, standard library, no model, network, GPU or simulator. Run in an evaluator checkout, never inside the policy process.

```sh
D=experiments/shared/codex-347-rua-final-command
python -B -I -S "$D/audit347.py"
python -B -I -S "$D/recount347.py"
python -B -I -S -m unittest discover -s "$D"
```

The first reader verifies the full worker and host evidence of 329/330 and the physical controls of 319/325 before joining the actual decisions. The second independently keys the measurements by ticket and command digest and decodes the recorded contact and predicate streams. It does not repeat simulation.

For a completed **322 four-table pilot**, keep the independent organizer plan and host-ledger seal (not the joined peer receipt). `--text` prints the counts; omit it for the complete keyed card. Supply `--worker` and `--worker-seal` only for a plan declaring dedicated worker receipts. Verify the corresponding participant identity separately. Example with the published 8B host:

```sh
python -B -I -S scripts/vla_diag_rua_final_command.py --text \
  --ledger experiments/shared/codex-330-rua-tabletop-paired-peers/pilot/ledger.json.gz \
  --plan db4ab3ba20a06d22c670eb3fed4b1894756acec622ad16d4b2f07a336f18dfb1 \
  --seal 4cac5d552183cbd50982a28f55050a3de4f2fbc31e1b2aa50944acd3f65da4af
```

This does not apply to a new skill, changed camera or response protocol, a larger transfer set, or an open controller replanning during the final block. Record and verify a new matched control bank in those cases. Neither extra inference time nor additional deployment performance can be inferred.
