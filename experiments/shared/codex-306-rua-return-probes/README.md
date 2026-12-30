# Does the supervisor change its answer when the tool changes its coding?

[Registration](../2026-12-30-codex-306-rua-return-probes.md) · [Reusable prompts and scorer](../../../scripts/vla_diag_rua_return_probes.py) · [Development](dev-card.json) · [Transfer](transfer-card.json) · [Raw readouts without images](transfer.json.gz) · [Prior live run](../codex-300-rua-live-split/README.md)

**The same visual supervisor requested zero retries when `true` meant retry and 326 when `false` meant retry.** Of those 326, 186 were on confirmed misdeliveries, 138 on already correct deliveries and two on an unresolved image. A larger retry count by itself does not demonstrate better feedback control. This experiment records proposed decisions on archived observations, not new actions, rescues or task successes.

## One observation, two instructions, two explicit answer maps

We used 146 transfer resets. Two forced first deliveries yield two different front/wrist pairs per reset. We asked where the first object was **without naming its goal**, once per image pair and encoding. We then asked three separate questions for each of two opposite user instructions on each image pair. The latter questions ask where the object should go, whether the two containers differ, and whether to move the object to the other container or leave it alone. No response is fed to the next call. The order of the semantic options is fixed. Only the two boolean labels change. This gives 292 × (2 + 3 × 2 × 2) = 4,088 actual model calls on transfer, not 4,088 independent tasks.

The enrolled Qwen3-VL-8B-Instruct worker used the same weights, image order, runtime and two literal token scores as in the prior live run, with a neutral `selection` argument and new questions. A tied score is `INVALID`, retained as a miss when the truth is known. True means basket, basket, mismatch or retry in the direct mapping, respectively. Reverse means the opposite. Each pair is queried twice, not flipped in analysis. No per-field best mapping is selected.

| Transfer question | Scorable / total | Direct correct | Reverse correct | Correct in both | Same literal twice / all | At least one tie |
|---|---:|---:|---:|---:|---:|---:|
| Current bin, no goal | 291/292 | 164 | 197 | 70 | 220/292 | 2 |
| Requested bin | 584/584 | 571 | 583 | 570 | 13/584 | 1 |
| Does the placement differ? | 582/584 | 287 | 306 | 37 | 507/584 | 23 |
| Retry or leave alone? | 582/584 | 289 | 304 | 118 | 325/584 | 58 |

Scorable means the required physical label is known, not that a valid reply was obtained. The independent reader checks placement over ticks 271–280 with no monitored finger contact, across all four previously executed continuations. It does not use the commanded destination as truth. One unresolved image affects location once, mismatch and retry twice, and intent never. A repeated literal is a pair of valid but identical tokens despite opposite meanings. It is not evidence of visual blindness.

### Why require paired decisions as well as a per-item score?

* **Change the actual placement.** With no goal, only 18/145 resets with two confirmed opposite placements yielded the right current bin on both images under both codes (146 resets total). With a fixed instruction, mismatch and retry each passed 0/290 eligible pairs out of 292. Both cameras change together; other scene details can change too.
* **Change only the instruction.** Holding the images fixed, the requested bin was correct for both goals under both codes on 278/292 image pairs. Mismatch passed 3/291 and retry 0/291 with resolved physical labels. The 118 individually robust retry answers were all on correct placements. One correct action on one image does not establish a reliable switch.
* **Same position, separate questions.** On 291 confirmed misdeliveries, 69 passed both location and intent under both codes. Of these, nine also passed mismatch, and none passed all four questions. On 291 correct deliveries those counts were 70, 15 and six. These are intersections of independently prompted behaviors, not internal model stages or a causal attribution to architecture or data.

As a descriptive breakdown, the direct mapping gave 291 holds on wrong placements, 289 holds and two ties on correct placements, and two holds on the unresolved image. The reverse mapping gave 186 retry / 83 hold / 22 ties on wrong placements, 138 / 118 / 35 on correct placements and 2 / 0 / 0 on the unresolved image. We did not run the proposed actions. They cannot be pooled with the older [four-branch evidence](../codex-293-rua-split-repair/README.md) as observed repairs.

The four development resets were separate: 112 calls, both-code successes of 3/7 location, 13/16 intent, 2/14 mismatch and 0/14 retry. The transfer panel was frozen before those calls. On transfer, 291.448 s of worker-side processing are included in 324.910 s of host waiting. Neither is the time to complete a robot task. File preparation, preflight and repeated image verification are outside the call timer. There is no simulated or deployment clock in this readout.

## Reproduce and use with another worker / 接入说明

From the repository root, Python 3.10+ standard library, no network or GPU:

```sh
D=experiments/shared/codex-306-rua-return-probes
python -B -I -S -m unittest discover -s "$D"
python -B -I -S "$D/exam306.py" plan
python -B -I -S "$D/exam306.py" dev
python -B -I -S "$D/exam306.py" transfer
python -B -I -S "$D/independent306.py"
```

The plan rebuilds inputs and identities but makes no calls. The primary audit verifies the two logs and prompt-to-view identities. The [separate reader](independent306.py) counts raw logits by fixed position and derives labels from contacts and placements. Expected development and transfer card digests: `c11f5a8cce014c8bf8c3f7eecbb68cb963b67cf92c6433a751828d7fea3af599` and `6312077eb5694a1936c15cd8dfaf6c863adb09b73543046d10994333219f553e`. Recounting does not recreate private pixels or authenticate hardware.

**接入自有模型**：在宿主端冻结两个相反首派和两条相反目标，分别调用 `prompt(first, instruction, field, code)`。位置题的 `instruction` 必须为 `None`。仅传问题文字和当次前、腕 RGB；每次独立作答，不能将上题结果、初始分派、文件名或裁判给模型。每个图对提供一条位置记录和两条指令各三条记录，即每个起点共 14 行、28 次真实请求。用 `summarize(rows)` 计分。每行仅含 `reset`、`frame`（有序图对的摘要）、`actual`、`target`、`field`、`direct`、`reverse`。物理标签为 `tray`、`basket`、`unconfirmed` 或 `ambiguous`；位置题目标为 `None`，其他题目标为对应容器。回答用 `true`、`false`，实测平分才为 `INVALID`。缺失日志不能伪补。通用函数不负责验证私有图像、模型身份与交还的物理真实性，正式评测必须先独立核验这三项。
