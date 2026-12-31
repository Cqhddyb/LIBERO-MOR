# Audit your own position-command adapter

[Registration](../2026-12-31-codex-364-rua-motion-audit.md) · [Single-file reader](../../../scripts/vla_diag_rua_motion_audit.py) · [Measured inputs](../codex-363-rua-single-arm-settling/README.md)

**先对照写入的命令，再看机械是否跟上。** 例如沿用 363 的 `fingers`：七个转轴和两个指端命令都没有变化，工具返回 OK，指端误差却超过预设容差。把“接口是否原样送达”和“机器人是否到位”合成一个成功标志会遗漏这个差别。

```sh
A=scripts/vla_diag_rua_motion_audit.py
python -B -I -S "$A" --published
python -B -I -S "$A" --example fingers > segment.json
python -B -I -S "$A" --input segment.json
python -B -I -S -m unittest discover -s experiments/shared/codex-364-rua-motion-audit
```

For your own trace `--input` only needs the script and Python 3.10+. No checkout of ASPIRE, simulator or model is needed. `--published` and `--example` also need the repository. The verifier reads all four 363 receipts; the example is one existing segment, not another trial.

### Instrument one controller call

1. Before dispatch, bind an external trial ID and segment `id`, the `rua-absolute-position-v1` schema, ordered `axes` (`name`, `role` arm/finger, `unit` rad/m, `tolerance` in that unit), `budget` in ticks, `start_tick`, and the control period `dt_s`. Log `planned` from the independently defined reference before transmission. Bind the reference to the same documented native actuator order as the write side. Do not reconstruct it from the actual write. This is not a converter for delta / velocity / OSC inputs, masked actions or continuous rotations with wrapping.
2. The host records one `executed` row per confirmed tick, including automatic settling. `tick` starts at `start_tick+1`; `sim_s` is **elapsed since segment start**. `applied` is the actual actuator setpoint at the write boundary, `measured` the complete measured positions after that step. Do not put the command into both. Do not replace an unobserved finger with a nominal opening. Missing dimensions invalidate the record.
3. Supply `terminal` (`returned`, `truncated`, `unknown_execution`), `reported_steps` and `tool_ok`. On unresolved delivery keep only the known prefix, both tool fields null. Stop; do not retry or append a later request. Never infer remaining credit or an endpoint for it. For a known truncation log the confirmed count and `false`. If even the planned prefix is incomplete the tool has **no** final tracking verdict. Do not remove such attempts from the experiment roster.
4. The result distinguishes changed setpoints on planned ticks (exact numeric comparison), repeats of the intended final setpoint, and other extra writes. End errors and tolerance checks compare the same measured position with both the intended and last written values. This is a final snapshot, not sustained holding. An OK outside intended tolerance is a diagnostic, not proof that a worker violated its own API. No action is issued, no retries are authorized and `task_score` stays null. A hash identifies the supplied record; it cannot establish that a host logged truthfully.

To compare Direct and Hybrid, give both paths equal total control and wall budgets. Count every extra hold. Audit camera access, ownership hand-backs, real waiting and the independent task verdict separately. Do not grant unlimited settling to one path or silently turn a truncated trajectory into a new attempt.
