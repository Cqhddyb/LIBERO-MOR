# Direct 与 Hybrid 接口校准：同一动作序列，换权是否改变实收内容？

[登记](../2026-12-31-codex-368-rua-contact-parity.md) · [成对核验](../../../scripts/vla_diag_rua_path_parity.py) · [单侧 358 规范](../codex-358-open-rua-hybrid-conformance/README.md) · [上游动作](../codex-367-atlas-depth-alignment/pilot.summary.json) · [校准计划](plan.json)

## 用自己的接口做检查

先用与被测策略无关的、预先承诺的连续命令，测试 Direct 和 Hybrid 的**传输是否保真**。这里两位写入者有意给出相同提案，仅在 Hybrid 开启委托。握手、路由与逐拍身份必须独立记录；只看终态无法判断谁实际写入。它不是让自主控制器在不同情境下强行给出相同动作，也不能用来评估重规划能力。

先查看一对完整样例。仓库根目录、Python 3.10+ 标准库，目标目录应不存在：

```powershell
$D = 'experiments/shared/codex-368-rua-contact-parity'
$pin = python -B -I -S "$D/example368.py" my-transport-test
python -B -I -S scripts/vla_diag_rua_path_parity.py my-transport-test/plan.json my-transport-test/direct.json my-transport-test/hybrid.json --pin $pin
python -B -I -S "$D/test368.py"
```

The example uses **black input and a synthetic sink**, not a physical camera or an actuator. Its placeholder read time is not a measurement. The two separate worker processes use the local [script](policy.py), not a third-party policy runtime. The private raw files contain commands; do not send them to an external service. No GPU or simulator needed. The host uses separate interpreters, not an adversarial sandbox. Run only trusted code.

1. Freeze `plan.json` before the test and keep its canonical SHA-256 independently. Bind the actual task, physical initial-state digest, complete [358](../codex-358-open-rua-hybrid-conformance/open_rua_hybrid_conformance.py) external-policy manifest digest, full native command tape digest, rate, horizon, wall limit and zero-based `delegate_at` and `return_at`. Use little-endian float32, action channel order as registered, C order, **no** file header. Compare within one action space; a seven-channel OSC delta is not a nine-axis absolute position command.
2. Collect two different instance IDs and non-overlapping request IDs. Each file contains the unmodified 358 `trace`, `initial_state_sha256`, and a `delivery` list in dispatch order. Require one complete Exam, one append and done. Terminal or unassigned time cannot cover a missing action charge. Each tick has one new capture and exactly two reads of that same immutable packet, even on Direct. Both workers must reply; do not omit the non-writer's wait. Do not resume or retry a dispatch with uncertain execution.
3. Each delivery carries `request_id`, `packet` (content SHA-256 independent of instance), `received` and `proposed` keyed by `brain` and `cerebellum`, the `applied` action digest, `writer` and the upper `delegate` flag. Bind the receiving ends, proposals, router, and native API input **at their own boundaries**. In this host the content is UTF-8 instruction, one NUL separator, then native RGB8 front image in HWC order. An equality check cannot establish sensor provenance without instrumentation. Distinct observations may have equal pixels; their frame IDs must still be fresh.
4. A `transport_parity` pass does not imply `input_parity`. Inspect `mismatched_indices`; on a mismatch never substitute a second render. Neither outcome supplies a task verdict, causal latency gain, physical tracking accuracy or score. For measured joint settling use [364](../codex-364-rua-motion-audit/README.md). For non-identical autonomous proposals use the [Open Control four-permission protocol](../../../docs/vla_diag_rua_open_control.md) instead.
