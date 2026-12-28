# Paired follow-up audit | 两条执行路径的达标、保持与终局

Unzip, change into this directory and run the command below. Python 3.10 or newer; no packages, model, GPU, network or repository required. It checks the public examples, not the underlying simulations. Compare the ZIP SHA-256 with the separately published digest before use. Local checksums do not prove authenticity.

解压后在此目录运行以下命令，核对五组已公开样例。仅需 Python 3.10+ 标准库，不下载数据。这是对已核实回执的复算，不是物理重放或新增试次。请先核对另行发布的 ZIP 摘要。

```sh
python -B -I -S verify239.py
```

`learned` uses all 272 common single-object requests at 68 starts (left TBD-VLA, right MolmoAct2). Both held whenever both had time to be checked (16 requests); at the end only 9 still passed together, 3 only left and 4 only right. These are policy trials, not online supervisor trials. This conditional subset cannot rank overall reliability. The four other folders split a fixed-command protocol control by development/transfer and normal/blocked. Left uses native gripper units, right deliberately omits a conversion. In `transfer_blocked` both still ended strict on all 16, but no pair had time to check both follow-ups. `null` means not comparable, not a zero success rate.

`learned` 左右分别为 TBD-VLA 和 MolmoAct2。共同起点 68 个，每起点 4 个同请求。共同可观察 16 对，均保持通过，终局 9 双成、3 仅左、4 仅右。其余目录是固定命令下故意注入的接口故障对照，开发与迁移不可混报。`transfer_blocked` 中双方终局均 16/16，但共同可随访为 0，保持对照应为空，不能记零分。

## Score a new evaluation

Use a fresh copy of the example structure. Fix the plan **before** trials and keep the printed pin separately. The examples are retrospective. Replace PIN with the printed digest. Omit `--after-pass` to reproduce the original reports in `expected.json`. See `endpoint_after_pass.json` for the optional cross-tabulation, not a replacement score.

```sh
python -B -I -S vla_diag_rua_followup.py freeze learned/plan.json
python -B -I -S vla_diag_rua_followup.py score learned/plan.json learned/receipts.json --pin PIN --after-pass
```

Use the exact JSON keys shown. `judge`, `left` and `right` bind the judge and two different execution profiles. Each pair fixes a physical `start`, a `request` including perturbations and two unique tickets. All IDs are nonzero 64-digit lowercase hex digests. Independently match clocks, sensors, permissions and reset state. Do not use policy self-reports. For each ticket supply the physical validator's `replay` digest, the seven `terminal` fields and `binding` = SHA-256 hex of `json.dumps([pin,ticket,replay,terminal],sort_keys=True,allow_nan=False,separators=(',',':')).encode()`. Same request and same replay must have identical terminal fields. The tool can check consistency, not the truth of supplied measurements.

A strict tick meets the requested predicate without monitored finger contact. `strict` requires the last ten strict ticks in succession. `strict_first` is the one-based end of the first ten-tick run. If absent use null; `strict` and `followed` are false and all three loss/hold fields are null. Otherwise `any_later_strict_loss` records any later non-strict tick, `endpoint_strict_loss` negates terminal success, and `followed` requires 20 more available ticks. `strict20` tests every one of those 20 or is null when not observed. No first hit, late hit and failed retention are different categories. Bounds reflect missing observations, not confidence intervals. A tick is simulation time, not inference latency.
