# Same tick, wrong episode / 同拍串图的公平性检查

[登记与结果](../2027-01-02-codex-505-rua-camera-origin.md) · [单文件宿主审计](../../../scripts/vla_diag_rua_camera_origin.py) · [受控错源](source505.py) · [报告](report.json) · [独立核算](audit505.py)

**同一拍、同一相机、同一像素，不一定来自同一局。** 正常缓存允许大脑和小脑读同一次采集；不能在环境复位或另一个并行实例中沿用其采集身份。给每一局分配新会话号，在取图处保留来源，在最终收图处核对。错源的整包不能进入有效成绩，也不能把拒收填成策略失败。

## Audit your multi-instance camera service

Python 3.10+ standard library. The two files come from separate trusted boundaries, not the policy. Keep the file commitments independently, including line endings. This minimal example is synthetic: two episodes happen to have identical front pixels at tick 12. The upper and the skill are permitted to reuse capture `front-A` in one delivery group. The bad log substitutes `front-B` for the skill without changing the bytes.

```sh
D=experiments/shared/codex-505-rua-camera-origin
PIN=89309108db1742958b5642eabf765663f2d05d9e18b034f7ad4087d7b4430ab9
python -B -I -S scripts/vla_diag_rua.py camera-origin-audit "$D/registry.json" "$PIN" "$D/valid.json" 859e7fb79b11163cd65a260336735b94cc204f39df9436e61a478c6f114d05d6 --require-clean
# Intentional rejection: read the JSON, expect exit 2.
python -B -I -S scripts/vla_diag_rua_camera_origin.py "$D/registry.json" "$PIN" "$D/wrong.json" 7c40c165f73c71b19c124177f4ee7fb7783d1bea615ed7d2143803e0ea13078b --require-clean
```

- [Registry](registry.json): `captures` has unique capture ID, host-owned reset session, camera, nonnegative completed-tick index and SHA-256 of the image bytes. Preserve these at acquisition. `requests` binds each unique read ID to its intended capture ID and atomic packet. A packet belongs to one session. A deliberately historical image must be requested as such. Use opaque IDs, not user or machine names.
- [Receiver](valid.json): `registry_sha256` binds the input file. Every request must occur exactly once, in any order. `source` is the actual acquisition ID, not a copy of `expected`; hash the delivered bytes after retrieving them. A valid cache hit preserves the original ID. [Counterexample](wrong.json): validate pixels **and** origin. A wrong source invalidates the entire packet even if the content matches. Multiple reason counts may overlap. With `--require-clean`, a complete mismatch report exits 2; bad evidence fails without a report. Without it, check `eligible`, not just the exit code.
- This is an offline check, not a runtime interlock. Use a trusted cache keyed at minimum by fresh session, camera profile and tick; validate again before handing frames to a controller. The check does not prove that arbitrary source stamps are authentic, enforce camera permissions, measure savings or identify a hardware bug. Keep camera service inside the wall budget. See also [live session isolation](../codex-249-rua-interleaved-hosts/README.md) and the [same-session age guard](../codex-481-rua-camera-age/README.md).

## Controlled substitutions on recorded inputs

We paired 16 instructions from four starts. Each instruction had two executions losing 2 or 9 ticks of planar motion. The upper saw the instruction, a front view after 125 ticks, and front and wrist views after 146 ticks. We tested the following hypothetical cache routes on the archived commitments. Each row uses the **same 32 sites**, 96 image slots. The host labels below were assigned for this intervention, not recovered from a live system. No new model calls, images, physical episodes or speed measurements.

| Route | Wrong slots /96 | Same bytes among wrong | Packets rejected /32 | RGB strict /32 | Rescues /16 | Harms /16 | Both losses passed /16 | In-sample ceiling /32 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| local | 0 | 0 | 0 | 24 | 12 | 4 | 8 | 32 |
| same_bytes | 32 | 32 | 32 | 24 | 12 | 4 | 8 | 32 |
| exchange | 64 | 0 | 32 | 8 | 4 | 12 | 0 | 32 |
| light_first | 32 | 0 | 16 | 16 | 4 | 4 | 0 | 16 |
| heavy_first | 32 | 0 | 16 | 16 | 12 | 12 | 0 | 16 |

`same_bytes` swaps only the earlier front frame. `exchange` swaps both current cameras between the two executions. `light_first` and `heavy_first` give both executions the same current views, respectively from the smaller or larger interruption. These are different ways for a shared cache to go wrong, **not** measured concurrency incidents.

**The last five columns intentionally bypass rejection.** They describe sensitivity, not valid run scores. We use the [481 calibrated image-change control](../codex-481-rua-camera-age/README.md) without changing a threshold. Take the decision for the supplied input, then look up the **recipient's** measured continuation or corrective branch from [476](../codex-476-rua-carry-compensation/README.md). Recovery and harm are relative to continuing. All nominal endpoints pass; they miss the process error. The two first-writer routes give the same 16/32 strict count, but very different rescues and harms. The ceiling is the best hindsight choice per distinct complete input, per wording. If both sites see one identical packet yet require opposite choices, even a perfect deterministic memoryless lookup can only get one of the two right.

The [two Qwen supervisors](../codex-485-rua-carry-supervisors/README.md) used only previously measured exact packets. Neither changed any decision within a wording; each stays at 16/32 per wording in all conditions. This is not evidence of robustness. The RGB control is a separate baseline, not a tool used by these models. No timings or branch outcomes are transferred from donor to recipient.

```sh
python -B -I -S scripts/vla_diag_rua.py example camera-origin --text
python -B -I -S "$D/audit505.py"
python -B -I -S -m unittest discover -s "$D"
```

Canonical report SHA-256 `1fc47227cfd7b62e667007e1f6a08c53b7940057b14f1dcf4d95a97f15663200`.
