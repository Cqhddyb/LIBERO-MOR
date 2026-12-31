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

## 接触期间换权：四段 MuJoCo 传输实测

[公开逐拍记录](transport.json.gz) · [配对报告](report.json) · [时间分解](timing368.py) · [采集程序](run368.py)

两条已知能在接触中交还的动作带，各走 Direct 与 Hybrid 一次。A 推黄油、B 推布丁；同一起点，两条相反指令。1,120 个控制拍有 1,120 次前视取像，两个独立脚本进程合计收到 2,240 份包并各自回复。每个调度点都在本机核对两端实收内容和提案、写入者、原命令与实际交给 OSC 的 float32 字节。Direct 对 Hybrid 的 **560/560** 对同拍输入相同。两个 Hybrid 各委托 30 拍，均在发出零基第 150 号命令前交还；两次交还前后（步后 150、151）都还在触及指定物体。四段均与原动作、物理状态、未舍入姿态/接触和逐拍信号相符，另进程独立无渲染复核 **4/4**。按已知原角色均严格通过，互换角色均不通过。

| 先后顺序 | 委托拍 | 模拟秒 | 控制墙钟 s | 其中相机 s | 等上层 s | 等技能 s | 单拍 >50 ms 的索引（零基） |
|---|---:|---:|---:|---:|---:|---:|---|
| A Direct | 0 | 14 | 9.632 | 3.606 | 0.211 | 0.155 | 0 |
| A Hybrid | 30 | 14 | 9.151 | 3.482 | 0.201 | 0.169 | 0 |
| B Hybrid | 30 | 14 | 9.293 | 3.587 | 0.157 | 0.121 | 0, 234 |
| B Direct | 0 | 14 | 9.720 | 3.694 | 0.214 | 0.162 | 0, 139, 157 |

**同一个总时间不描述每一拍。** 四段控制合计 37.796 s，采集与分包 16.236 s（其中相机 14.369 s，占墙钟 38.0%，不能再加一次），两端往返 1.390 s，调度及物理与记录 20.117 s，余项 0.053 s。事后对照 20 Hz 名义周期，四段首拍的相机工作各自已花 101.191–151.184 ms；其余 1,116 拍中另有三拍控制时长超过 50 ms。首拍照常计入控制墙钟，未按预热免计。**不是**七次超时或丢帧：仿真在取像和询问时停表，运行约束是整段 120 s，不是每拍 50 ms 的实时调度。不能由两对顺序执行推断 Hybrid 更快或模型本身的推理时间。

The two processes deliberately replayed identical proposals. Their recorded routing is checked independently of the physical outcomes. These are two directions at **one** known start, not four independent tasks, an autonomous takeover decision, full-body humanoid commands, a trained controller result or a third-party ASPIRE deployment. Private traces passed the original single-trace and new pair checks. The following commands verify the **projected** public evidence, command digest chain, independent replay commitments and clocks, not the origin of private sensor pixels or the omitted raw commands. There is no permission to reissue these keys.

```sh
D=experiments/shared/codex-368-rua-contact-parity
python -B -I -S "$D/read368.py" --verify ac45f37b5d89987795e346dd7947b0b18216f1afc287c73124ec6686d0fc76b2
python -B -I -S "$D/timing368.py"
```
