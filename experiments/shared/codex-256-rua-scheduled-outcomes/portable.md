# RUA scheduled-outcome audit / 按计划局数复核 RUA

Use only on the evaluator side. 给评测方使用，不要把裁判、私有状态或答案发给模型。

1. Freeze the protocol **before** observing results. Commit the plan digest outside the host.
   先固定题单、协议、截止时刻、两臂执行顺序和独立裁判。每个起点、任务、指令版本及故障构成一个 `case`，每侧试次有不同的 `key`。参考 `transfer-plan.json`。
2. Validate each live receipt and its executed prefix independently. Only then commit the ledger digest.
   用实际执行的命令和状态独立核验每局，不用技能返回值或模型自报判成功。执行中断只核已发生的前段；缺整局或不明执行状态必须停查，不得用占位符或补跑取代。
3. Score every scheduled pair. 读 `paired.physical` 的上下界、`physical_common` 的共同完整子集、`strict_in_time` 的按时物理达标和 `verified_done` 的按时报对成功。`newly_accepted` 说明多收到的回答中，哪些真正确认了成功。超时不是 `FAILED`。每一项的 `net` 都是右减左的**个数**，除以该项 `n` 才得到比例差。

## Running the offline kit / 离线使用

Python 3.10+, standard library only. Verify the detached archive hash before extracting. Run inside the extracted directory. 仅需 Python 标准库；先核对包外发布的 SHA-256，再解压到新目录。

```sh
python -B -I -S check_scheduled.py verify
# Before launching, commit the returned plan_pin / 评测前独立保存题单摘要
python -B -I -S check_scheduled.py plan my-plan.json
# After independent physical checks / 宿主独立验真后保存回执摘要
python -B -I -S check_scheduled.py ledger my-ledger.json
python -B -I -S check_scheduled.py grade my-plan.json my-ledger.json --plan-pin PLAN_PIN --ledger-pin LEDGER_PIN
```

Replace `PLAN_PIN` and `LEDGER_PIN` with the earlier saved values. `verify` recounts only the included example. `grade` uses only the two files you supply. Neither command executes a model. Use `transfer-plan.json` and `transfer-ledger.json` to try the command structure. The included transfer example has eight pairs. Its six extra timely answers include one correct success declaration, four missed successes and one correct failure. The two pairs in `development-*` are a different split. 附带结果是固定路由、同一代理、两种相机读取服务的对照，不是新模型的分数，也不是 Direct 和 Hybrid 两种能力的排名。

## Contract

For a fixed-horizon lockstep evaluation with one live wall deadline including terminal reporting. A policy may not author its own timing, judgment or evidence. Reuse the supplied example as a **schema**, never as evidence for a new agent. For a paired Direct/Hybrid study, predeclare the differing control authority and its service profiles; require the same scene, task, legal observations, common wall and tick budgets, command semantics, judge and platform. Do not mix an offline branch lookup with a live trial. A passing projection does not prove those conditions were met.

* `version`: `rua-scheduled-v1`. `shared` binds the complete common protocol including compute environment, user-facing permissions, worker, input and clock contracts. `judge` binds the independent evaluator. `left` and `right` are distinct hashes of the two registered conditions. `horizon`, `hz`, `limit_ns` and `cameras` are positive integers. `pairs` is an ordered list of `{case, first, left, right}`: a unique condition ID, service executed first (`left` or `right`), and two unique trial keys. All identifiers except `first` are lower-case SHA-256 hex strings.
* The ledger has `plan` (the external plan pin) and `rows` in pair order, first service first. Each row repeats `case`, `shared`, `judge`, sets `service` to the condition pin and `evidence` to a unique raw receipt hash. Include `grants`, `returns`, `direct_ticks` and `control_ns` (time of confirmed final physical tick, null only for a verified truncation). A grant count is not a trial count. Compare returns separately; an ownership audit must verify actual hand-back independently.
* `cost`: the `timed_report` fields `key`, `ticks`, `wall_ns`, `camera_ns`, `call_ns`, `strict`, `final`. All waits are disjoint blocking intervals in the host clock. Do not add model-reported inference time to the round trip. `strict` is Boolean only on full motions. `final` is null for truncated or already-expired control. A full motion with a late last tick keeps its verified physical label, not an on-time credit. Only an observed deadline cutoff may be incomplete in this protocol. A dropped record, early failure outside this protocol or unverified prefix requires a separate audit.
* `final` otherwise reproduces the trusted declaration-window record, with `frame`, `elapsed_ns`, `control_ns`, `sensor_ns`, `other_terminal_ns`, `reply_interval_ns`, `wall_reached`, `delivered`, `status`, `choice`. The four phase lengths sum to `elapsed_ns`. Only `received` strictly before the deadline has a choice (`DONE` or `FAILED`). Use null for `sensor_expired`, `reply_expired`, `not_received` and `invalid`. No partial camera bundle. A timeout during the terminal **report** does not erase the physical outcome.
* `paired`: physical labels unknown after a cutoff get both admissible binary values. Sum pairwise minima and maxima separately for the two side counts, gains, losses, changed outcomes and net count. These bounds are individually attainable; different extrema may require different completions. They are **not** confidence intervals or predictions. Receipt coverage and deadline credit are observed events, not imputed. `by_first` keeps each run order separate; absent opportunities give null, not zero.

For new inputs use `roster(plan)` before execution, `digest(ledger)` after independent validation and `score(plan, ledger, plan_pin=..., ledger_pin=...)` from `vla_diag_rua_scheduled`. Digests use compact sorted-key JSON, `ensure_ascii=True`, no trailing newline. Keep both digests off the measurement host. They detect changes relative to those commitments, not fabricated source evidence. The example is a retrospective projection of already registered trials, not a new prospective experiment.
