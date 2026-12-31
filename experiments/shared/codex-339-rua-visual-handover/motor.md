# When physical replay is not enough

**拒绝计分。** 64 条已执行动作都有独立物理核对，但同请求、同拟合、同历史下出现了不同的输入包。20 个不合格权限对对应 8 个不同的冲突时刻。控制器的提案恰好没有随之变化，不能证明另一位参评者也不受影响。保留完整名册和异常，既不删题也不把整组记为 0 分。

[Registration, including the stop](../2026-12-31-codex-339-rua-visual-handover.md) · [Training check](motor-gate-card.json) · [Qualified starts](motor-starts.json) · [Separate audit](motor-audit14.json) · [Rejection card](rejected-card.json)

## The proposed question

Does switching between controllers help when both have seen the test object in the visual calibration images but neither has a reaching demonstration for that object in its current motion bank? Four starts (two objects × two layouts) each had two instructions. We crossed all eight requests with two motion banks and four writer permissions. This is **32 matched contrasts, 64 executions**, not 64 independent tasks. All four training-side checks passed. The image classifier and fixed reach slot are engineering controls, not evidence of semantic zero-shot generalization by a VLA.

## Why there is no answer from this run

A verified action tape establishes the physical path taken. It does not establish what the actor saw. A comparison between permissions requires identical pre-action packets, proposals and delegation on identical executed histories, including the query at which commands first diverge. Time is zero-based. Later packets are downstream of different histories and do not enter the test.

| Check | Compared pairs | Decision comparisons | Packet disagreements | Rejected pairs |
|---|---:|---:|---:|---:|
| Same request and bank, different writer permissions | 96 | 2,096 | 22 | 20 |
| Same request and permission, different bank | 32 | 32 | 0 | 0 |

With different banks there was only one comparable query per pair: the initial one. These 32 matches say nothing about later agreement. Within each bank, state commitments agreed through every common action prefix. The differences were in packet commitments, not upper proposals, skill proposals or delegation choices. A single differing packet can appear in several pair comparisons. Grouping by request, bank, complete command prefix and decision tick gives **eight** distinct conflicts across six of 16 quartets:

| Request | Bank 1 | Bank 2 |
|---|---:|---:|
| `130p` | 240 | 70, 220 |
| `130r` | 180 | 40, 150 |
| `132p` | 40 | none |
| `132r` | none | 160 |

The remaining four requests had no detected conflict; no subset gets a score. For example, `130p1A` and `130p1D` received different packets at decision 240 despite matching earlier commands and states. The recorded hashes do not identify the changed channel, magnitude, renderer or cause. Do not label this a camera failure, a model failure or a comparison of training coverage.

## Two different checks failed

1. Online execution 14 completed. Its initial replay process stopped during the same-tick input/JIT check **before** reading the command tape. The original failure was retained. A separate authorized, fresh physical audit checked the online start and all 280 stored commands, hand positions, state digests and physical judgment, with zero new actor calls. This accounts for 13 regular pairs + 1 supplemental audit + 50 regular pairs. No online key was reused.
2. The full-panel reader subsequently rejected the within-bank input comparison above. The separate tape audit neither explains nor repairs that rejection.

## Reproduce the refusal

Python 3.10+ and NumPy, from a source checkout, with [part 1](rejected-1.json.gz) and [part 2](rejected-2.json.gz). No acquisition, simulator, GPU or model required.

```sh
D=experiments/shared/codex-339-rua-visual-handover
python -B -I "$D/prefix_rejection339.py" --verify "$D" --pin 4264d7ea43479bc1755c46139ff6abf42f6de9d826f2f53c5c8b385cca3eb221
python -B -I -m unittest discover -s "$D" -p 'test_prefix_rejection339.py'
```

Exit 0 means the **refusal** was reproduced. The reader checks the ordered keys, start, writer, time, proposals, state and command commitments. The tests also group histories independently. The public evidence omits terminal judgments, raw packets, poses and action values. It cannot independently certify the private replay or reconstruct the unredacted record. `eligible=false`; both `participant_score` and `exposure_effect` are null. Do not use these files as an eligible two-condition panel.
