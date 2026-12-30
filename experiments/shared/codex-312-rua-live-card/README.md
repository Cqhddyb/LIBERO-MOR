# From one live RUA ledger to a diagnostic card

[CLI](../../../scripts/vla_diag_rua_live_card.py) · [Registration](../2026-12-30-codex-312-rua-live-card.md) · [Clock and hand-back tests](test_live_card312.py) · [New supervisor](../codex-309-rua-named-skills/README.md#try-an-external-supervisor)

**中文接入**：从仓库根目录运行下面的自检。不必下载模型、不需要仿真器。两份已封存的宿主自检各有一次首问拒判和一次次问拒判，最多 12 段，只签发 9 段，9 段都准时交还；剩余 3 段不是丢失的交还。`score` 必须为空。要测自己的上层模型，按 [305](../codex-305-rua-live-camera/README.md) 冻结计划并保留当时的摘要，执行后给本工具传原始 `ledger.json`，不要传汇总表，也不要从待验日志反推可信摘要。输出既有精简文本也有可机读的 JSON。

```sh
python -B -I -S scripts/vla_diag_rua_live_card.py --example --text
python -B -I -S -m unittest discover -s experiments/shared/codex-312-rua-live-card
```

The examples read the two distributed **host self-tests**. They do not start a robot or query a model. For a new participant, use a **single** preselected host profile for the cohort, [301](../codex-301-rua-live-entry/README.md) or [305](../codex-305-rua-live-camera/README.md). Record the trusted plan SHA-256 at freeze. Finish the host run including independent physical replay. With `$OUT` and `$PLAN` from that run:

```sh
python -B -I -S scripts/vla_diag_rua_live_card.py --ledger "$OUT/ledger.json" --plan "$PLAN" --text
python -B -I -S scripts/vla_diag_rua_live_card.py --ledger "$OUT/ledger.json" --plan "$PLAN"
```

Both commands run the original host reader first. No model, optional Python package, private image, action array or simulator is required for reading. Retain the sealed ledger digest independently: a plan pins the participant and schedule, **not** future results. The host cannot prove that an untrusted executable used its declared checkpoint. Audit worker-specific logs separately. Missing or uncertain deliveries fail validation; the tool never fills gaps, retries a question or starts a new episode.

## What the card distinguishes

| Question | Read | Do not substitute |
|---|---|---|
| Did the host honor control ownership? | `control.issued`, `returned_on_tick`, `unissued_after_invalid`, `complete_paths` | Maximum possible grants or task SR |
| Did the supervisor change a correct delivery? | `score.decisions.retry_when_ready` versus `retry_when_wrong` | Overall retry rate |
| Can it handle either initial dispatch? | `same_instruction_both_dispatches`; also inspect opposite instructions on the same dispatch | Two independent tasks or a product of marginal rates |
| What did a retry do? | `rescued_at_requested_destination` versus `retry_gain_at_chosen_destination` and `retry_loss_at_chosen_destination` | Subtracting counts with different second destinations |
| Did both objects finish safely? | Read strict, witnessed and low-impact separately | Treating lost transport evidence as proof of failed placement |
| Did the host or the worker cost time? | `timing.by_return` at 280 and 560; each has its own question denominator | The wall/simulation difference as pure inference |

The first dispatch is prescribed, and the fixed skills use privileged geometry. The supervisor sees only the current front/wrist images and a question containing the user instruction. This is closed-loop supervision **after** the prescribed dispatch, not a score for choosing the first action, direct motor control or free-form planning. Registration IDs, clocks and judges stay outside the policy input.

## Add durations only within their parent

For every row, before aggregation, the reader reconciles the integer nanoseconds:

```text
elapsed       = reset + control + judge + renderer_close (if separate) + outside_other
control       = blocks + camera + blocked + decision_other + control_other
camera (305)  = production_1 + production_2 + camera_other
wall_minus_sim = control − actual_ticks × 50,000,000 ns
```

`blocked` is time awaiting replies, including queue and transport. `model_compute` is unknown. The first 305 production at 280 includes renderer creation. There is one renderer per reset, but **two real RGB pair productions per question**, not a cache hit on the second read. Uninstrumented camera details in 301 are `null`, never zero. The residuals are unclassified overheads, not model inference. The primary clock excludes prebuilding and separate replay. Statistics give count, sum, median and nearest-rank P95. Add totals, not medians or percentiles. Durations summed across concurrent trials are not batch wall time. Do not compare host timings from different camera profiles as model speed.

## A real participant: account for camera and response time separately

[Participant card](participant.json) · [Rebuild from the verified archive](transfer312.py) · [Named-skill experiment](../codex-309-rua-named-skills/README.md) · [Matched run](../codex-311-rua-live-interface-pairs/README.md)

```sh
python -B -I -S experiments/shared/codex-312-rua-live-card/transfer312.py verify
```

The command reads the host submission from the recorded transfer archive and verifies it against the original plan, host report and hand-back counts. It neither loads the model nor executes the simulator. Expected digest: `716786cde89d7f6b86512b6eb7eec6d3e0031651e53f8d618890d322e0caeb5a`.

Of 584 positions, 583 reached tick 840, and one tied reply ended the path at tick 560. All 1,751 issued blocks returned on time. The 277 strict finishes include 164 without a confirmed retry transport. The supervisor retried every correct delivery (291/291) as well as every wrong one (291/291); two first placements remained unresolved.

| Decision | Questions | Camera median / P95 (s) | Blocked median / P95 (s) |
|---|---:|---:|---:|
| Tick 280 | 584 | 2.864 / 3.122 | 0.132 / 0.354 |
| Tick 560 | 584 | 0.404 / 0.517 | 0.100 / 0.271 |

The first camera charge includes creating a renderer. There were 584 renderer instances, 2,336 actual RGB-pair productions and **zero** pixel cache hits. Per-trial medians were 42.000 s simulated, 17.487 s control wall time and −24.508 s for the paired wall-minus-sim difference. Camera (3.266 s) and blocking (0.265 s) are already inside control. The elapsed median including reset and other overhead was 19.252 s. Compute differences per trial before summarizing. A negative difference in lockstep does not establish real-time deployment performance.

**中文读卡**：先检查交还是否完整，再分开读相机、宿主等待和执行时间。不要把首问建立渲染上下文的开销算成模型慢，也不要把同一局内复用渲染器当作复用旧图。单份宿主日志不含工作端内部计时，故 `model_compute` 是 `null`；另存的工作端日志才支持报告每问本地耗时中位数 70.3 ms。不能用宿主等待替代该值，不能跨相机实现给模型排速度名次。
