# A returned grant need not be a completed action block

[Registration](../2026-12-29-codex-261-rua-grant-delivery.md) · [Original live run](../codex-150-rua-live-budget/README.md) · [Paired outcomes](../codex-256-rua-scheduled-outcomes/README.md) · [Evidence](card.json) · [Standalone checker](../../../scripts/vla_diag_rua_grant_delivery.py)

**Both hosts returned every issued grant by count. Only one delivered every planned skill action.** This is a retrospective accounting check on the *same* 16 transfer runs. It adds no controller, robot trial, or evidence of callback identity. The live Qwen3-VL-8B supervisor made the same recovery decision in all eight pairs. The simulator waited for calls; the 14-second host clock did not. The host supplied the first 240 ticks, leaving 40 ticks after the decision.

| Same eight transfer requests per host | Repeated camera reads | Same-frame cache |
|---|---:|---:|
| Return count / issued skill grants (whole run) | 216/216 | 220/220 |
| Whole skill blocks / planned skill blocks (whole run) | 215/220 | 220/220 |
| Acknowledged / planned skill ticks (whole run) | 2,155/2,200 | 2,200/2,200 |
| **After decision**: full / partial / issued with zero ticks / never issued | **23 / 1 / 0 / 4** | **28 / 0 / 0 / 0** |
| After decision: acknowledged / planned skill ticks | 235/280 (83.9%) | 280/280 (100%) |
| After decision: direct ticks | 40/40 | 40/40 |
| After decision: all ticks | 275/320 | 320/320 |

**Where did 45 ticks go?** In a motion cutoff at tick 255, only five of the final issued block's ten actions were applied. The remaining five were lost **inside** a grant and two later grants never started. A sensor cutoff at tick 260 prevented two more grants. Thus 40 of the 45 missing actions belonged to blocks the host never issued. Counting only callbacks hides both kinds of lost action. Including the common supplied prefix raises apparent skill-tick coverage from 83.9% to 98.0% on the repeated-read side.

The difference occurred in two pairs; six had equal coverage. These counts are conditional on the accepted branch: `RETRACT` assigns all four remaining blocks to the skill, while `RETRY` uses two direct blocks then two skill blocks. Across eight requests that leaves 280 skill ticks and 40 direct ticks, **not** 320 skill ticks. Both incomplete physical outcomes are unknown. Neither acknowledgements nor successful returns mean that the task succeeded. There was no change in strict success on [the six common complete pairs](../codex-256-rua-scheduled-outcomes/README.md). No inference about model improvement or continuous-time Pace follows.

The two development pairs are separate: 56/56 full skill blocks and 80/80 after-decision skill ticks on each side. Neither selected direct control, so direct coverage has no denominator there.

## Verify the measurements

From the repository root, Python 3.10+, no simulator, GPU, checkpoint or network:

```sh
D=experiments/shared/codex-261-rua-grant-delivery
python -B -I -S "$D/card261.py"
python -B -I -S "$D/independent261.py"
python -B -I -S "$D/test_delivery261.py"
# Also recheck the older replay, clock, branch and declaration readers (NumPy and Pillow).
python -B -I "$D/card261.py" --source
```

The [main check](card261.py) binds the raw episode to the previously checked schedule and calls an [independent reader](independent261.py) that enumerates physical tick sets rather than dividing observed ticks by block size. It does not simulate the unobserved suffix. Avoid adding 150, 256 and 261 denominators.

## Bring your own host / 在自己的宿主上使用

Copy `scripts/vla_diag_rua_grant_delivery.py` only. `card.json` contains `splits.transfer.plan` and `splits.transfer.ledger` examples. Use **your own** protocol identity, role map and records. A digest detects edits relative to a trusted commitment. It does not authenticate the source of an action log.

1. Before execution, bind the shared policy, initial states, camera services, clock rules and branch decoder under `protocol`. Set `block` in physical ticks and `cut` to the number of ticks **before** the decision. `branches` maps each admissible result to a string of `D` (direct) and `S` (one grant) blocks; the prefix must agree. Freeze independent `case`, `left` and `right` identifiers for every pair. Keep the printed pin outside the worker.
2. Independently confirm an uninterrupted, acknowledged prefix of each chosen schedule. For every key record the admitted decision, `ticks`, `direct_ticks`, issued `grants`, observed `returns` and a distinct digest of the source record as `evidence`. Bind `{plan: PLAN_PIN, rows: [...]}` in the trusted recorder using the module's `pin` function. Do not let the agent provide the authoritative counts.
3. Run the checker with the two external commitments. It keeps the two arms visible but leaves `paired` null if any decisions differ. `after` excludes the common prefix. Only the entire run has observed return counts. `0/0` means not applicable. Use a separate [identity audit](../codex-259-rua-handback-obligations/README.md) when explicit IDs and fixed deadlines exist.

```sh
python -B -I -S vla_diag_rua_grant_delivery.py freeze plan.json
python -B -I -S vla_diag_rua_grant_delivery.py grade plan.json ledger.json --plan-pin PLAN_PIN --ledger-pin LEDGER_PIN
```

**适用边界**：只用于已接纳决定、定长技能、逐拍确认、只可能在尾部截断的协议。没有决定、允许提前成功交还、跳过中间块、续跑或动态改派时，不要删掉这些局后再用本表报全量；应记录真实事件并另行审核。`returns` 仅是全程数量，不能据此倒推出每一笔委托的交还身份和时间。未执行的拍是预算缺口，不是失败标签。
