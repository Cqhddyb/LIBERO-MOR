# 一次委托有没有帮上忙？ / Paired authority card

[实验记录](../2026-12-31-codex-370-rua-paired-diagnostic-card.md) · [标准库读者](../../../scripts/vla_diag_rua_authority_card.py) · [合成接入测试](test370.py) · [任务定义](../codex-367-atlas-depth-alignment/README.md)

这张卡只回答一个问题：**相同大脑和小脑都发出原生动作提案后，允许大脑交权，任务结果改变了吗？** 比较的两条路径都要付双方的等待成本。委托次数、按时交还、命令改变、真正救回和破坏原成功是五个不同的数。分母是请求数；一对物体的两种相反指令共用一个起点，绝不是四个独立场景。需要工具调用与失败重试的监督代理请改用 [366](../codex-366-rua-process-report/README.md)。

## 真实样例：留出 kitchen，46 对权限对照

[打开离线报告](kitchen/report.html) · [逐请求 CSV](kitchen/requests.csv) · [汇总 JSON](kitchen/card.json) · [369 物理与模型证据](../codex-369-rua-alignment-authority/README.md)

首帧视觉大脑 + 示教动作头，与同一大脑可选择委托给视觉原型小脑的版本。10 次授权中只有 8 次真的改变命令，全部纠正了选位。选对且实际触到目标从 10/46 变为 17/46，但末窗对齐、低影响和严格成功都为 0/46 对 0/46。这是**两套配置都没有完成任务**，不是两者等效。若把末窗对齐单独放宽到不区分移动对象，仍然为零。两端已在控制预算内顺序计费，不能把脑端自身计算耗时重复加到往返时间上。

```sh
python -B -I -S scripts/vla_diag_rua_authority_card.py --example --verify experiments/shared/codex-370-rua-paired-diagnostic-card/kitchen
```

这条命令会重新校验 369 双阶段证据而不是把 `card.json` 当输入。收据投影 `dfa62acb003327fb9656920d814cc1e41c5a3ec045c1d1456d634185051adf6c`，规范卡 `8a7039567fcb14258fd7880d38e6f150492b78d702e2611145c6079926f95dbf`。私有原件检查、离线投影和原物理台账分别封存，摘要并不相同。

## Use with another controller

Python 3.10+, repository root, no external packages. This narrow comparison is for **one shared initial frame, two deterministic full-horizon proposals, one optional delegated prefix and a single hand-back**. It is not the per-tick camera track, a general code agent, a test of network security or the continuous-physics Pace track. To assess strategies that replan from different post-action observations, do not force their later proposals to match. Use [Open Control](../../../docs/vla_diag_rua_open_control.md) instead.

1. The host chooses at least two distinct, ascending [qualified reset indices](../codex-367-atlas-depth-alignment/requests.csv) **before inference**. Hash both controllers, model revisions, any training split, observation and action conventions, grant request, return rule, elapsed clock policy and independent replay protocol into a policy SHA-256. Register all four cells per reset, e.g. `python -B -I -S scripts/vla_diag_rua_authority_card.py --register 24 25 26 27 --policy POLICY_SHA256`. Store stdout as the plan object and publish the stderr plan hash independently. Registration does not execute or authorize a trial. Pin the actual physical order too; balance it across roles.
2. Construct a `{"plan": <object>, "trials": [...]}` JSON (or gzip) **on the evaluator**. Use the schema below. The host must check raw input and action delivery, commit the key before issuing it and compare a separate non-rendering replay. Any unknown status closes the attempt without retry or headline score. Do not send the ledger, BDDL, layout keys, labels or reference motions to the policy. Only the two action endpoints receive the same instruction and one new 256² front RGB; the option guard may use declared robot feedback. No consulting the evaluator during control.
3. Seal the entire projection independently. Hash is SHA-256 of `json.dumps(obj, sort_keys=True, separators=(',', ':'), ensure_ascii=True, allow_nan=False).encode('ascii')` without a newline, not the compressed bytes. For a CLI round trip see the synthetic example below. A contributor who can replace the evidence **and** both pins can forge a run. Require independent escrow and original host evidence for score approval.

```sh
python -B -I -S scripts/vla_diag_rua_authority_card.py --ledger trials.json.gz --plan PLAN_SHA256 --seal SEALED_PROJECTION_SHA256 --out my-report
python -B -I -S scripts/vla_diag_rua_authority_card.py --ledger trials.json.gz --plan PLAN_SHA256 --seal SEALED_PROJECTION_SHA256 --verify my-report
```

`--out` requires a fresh directory; `--verify` recomputes every file. `report.html` has no scripts or external assets. `requests.csv` has one row per matched request; empty means unavailable or no event, not zero. `card.json` includes exact counts, wait times in ns, and the signed difference and interval as numerators over the number of requests. Keep `host-declared` separate from verified host archives: the reader recomputes the physical **judge**, not the simulator, model identity, capture, action splice or return trigger from raw data.

### Host projection

Store in canonical order (not necessarily chronology): each registered index, role 0 then 1, each Direct then Hybrid. One object per execution:

| Field | Requirement |
|---|---|
| `mode`, `status`, `request`, `policy` | `direct` or `hybrid`, `executed`, request SHA-256 for this role and controller specification SHA-256. |
| `front`, `reads`, `packets` | Exact published initial front digest, `1`, two SHA-256 digests as actually received (brain, skill) of the same text + image packet. No re-capture, cross-reset reuse or free second read. |
| `proposals`, `request_grant` | Two objects, brain first, each `{"commands": <full proposal SHA-256>, "quadrant": <0..3 or null>}`; boolean request from the upper controller, including in Direct. Both endpoints must produce identical proposals across modes. Optional quadrant order is left/far from camera, left/near, right/far, right/near. It is a slot label, not an object detector or a success label. |
| `owners`, `return_reason` | Exactly 280 actual writers: all `B` in Direct; Hybrid with grant has a nonempty prefix of `S` then `B` through the end. `feedback`, `cap`, `scheduled` or null without grant. Report feedback only for an observed return trigger, not a fixed-length script. |
| `clock` | Integer ns, positive. `control = acquisition + brain_wait + skill_wait + dispatch`, below 120 s. Acquisition includes capture and packet preparation. Dispatch includes physical advancement and in-loop work. `brain_compute` and `skill_compute` nested in the two sequential waits, not added twice. Setup, warmup and verification outside this clock. |
| `motion`, `replay` | Motion keys `key` (unique commitment), `start` (plan reset digest), `states`, `raw` (state and unrounded measurement commitments), `commands` (actual 280×7 little-endian float32 bytes SHA-256), `sim_us=14000000`, `signals` ([367 schema](../../../scripts/vla_diag_atlas_depth_alignment.py)). `replay` is the digest of the **independently measured** motion, not a self-report. |

A wrong-role judge uses the same signals once; it is not another trial. `first` distinguishes target-only, protected-only, simultaneous onset and no contact. `contact_at_return` refers to contact on the last delegated step, not a claim of causation. The 95% paired interval uses 10,000 draws over whole resets, Python RNG 370 and nearest-rank percentiles. `leave_out` is `[net change, remaining requests]` after excluding a workspace–object graph (null if none remain). Estimates apply only to this qualified panel; identical outcomes do not establish equivalence.

### Synthetic round trip (invented physics and clocks; never use as task evidence)

```sh
python -B -I -S experiments/shared/codex-370-rua-paired-diagnostic-card/test370.py
python -B -I -S -c "import runpy; t=runpy.run_path('experiments/shared/codex-370-rua-paired-diagnostic-card/test370.py'); x=t['demo'](); open('toy.json','xb').write(t['encode'](x))"
python -B -I -S scripts/vla_diag_rua_authority_card.py --ledger toy.json --plan e6f6a67c02f3d54dfd64a3523d5da06195cb884117b635a9e56ee0b46c8a4605 --seal fe5dbb925d2ceaa4d72730756ed0c0984c2045c97b7487f33b71b1f6d4b3c073 --out toy-report
```

The toy has one request in each transition cell: both marginal strict rates are 2/4 yet one rescue cancels one harm. Its wall times, contacts and trajectories are fabricated for schema checks only.

### Check the actual continuous controls before export

Import `vla_diag_rua_authority_card` from `scripts/` in the **host**, not the policy. `inspect_actions(owners, brain, skill, applied)` validates three independent little-endian float32 byte arrays, each 7,840 bytes: the two endpoint outputs and the sequence actually written. Even signed-zero changes are caught. Each row must use the same continuous OSC contract, not a quantized variant. `project_trial` additionally binds the received payloads, application receipt and the independent non-rendered replay to a single submitted row. Example after successful execution:

```python
trial = card.project_trial(
    registered_plan, index, role, mode,
    front=front_rgb8, reads=physical_read_count,
    received=(brain_received, skill_received),  # actual ASCII instruction + b'\n' + RGB bytes
    proposals=(brain_bytes, skill_bytes), quadrants=(brain_slot, skill_slot),
    requested=upper_requested_grant, owners=actual_writers, reason=return_reason,
    clock=clock_ns, applied=actual_dispatch_bytes,
    motion=host_motion, replayed=independent_replay_motion,
)
```

Never fill the two `received` fields with copies of the outgoing manager packet, or set `applied` from a proposal. Use separate process or hardware receipts and actual clock measurements. This code is a validator, not a sandbox or hardware attestation. [`private370.py`](private370.py) is a narrower second pass used by the original host: it checks the archived applied action files against both fitted proposal digests and all selected bytes, not original evaluation pixels. It is **not needed** to reproduce the public card.
