# Did the interface preserve the intended commands? / 动作接口验收

**English.** Run the two checks separately in a fresh extraction. Never attach this tool to a live robot. It reads only local records and never sends commands. Python 3.10+; the second command also needs NumPy.

```sh
python -B -I -S channels.py verify
python -B -I channels.py measure /path/to/nine-logs --mode q7
```

`verify` rebuilds **our** paired reference counts from public receipts. The controls use fixed commands from two previously recorded sources, with no model calls after intervention. One source at a time, the same 63 starts are used again at each scale. The original and both-channel arms are reused. Do not sum denominators. Four-bit keys are **original, translation only, rotation only, both**. For example `1110` loses a strict completion only when both groups change; `1011` loses it only for translation in isolation. The contrast is both − translation − rotation + original, averaged over starts. It is not an attribution to model architecture. The reference reader cannot re-simulate private command tapes.

`measure` checks **your** disconnected transport. Record one fixed command stream at the policy output and both sides of each interface. Hold the first 120 commands and the gripper unchanged. For ticks 121–280, use `q7` (15 levels) or `q127` (255 levels): for each affected float32 channel, multiply in double precision by 7 or 127, round to nearest integer with ties to even, then divide by the same number and cast to float32. Preserve the signed zero of unedited channels. `xyz` edits columns 1–3 only and `rot` columns 4–6 only, in one-based OSC convention. Do not replan between conditions.

Use a dedicated directory with **exactly nine** regular, distinct files. C-order NumPy `.npy` v1/v2, little-endian float32 `[280,7]`, finite and normalized to `[-1,1]`. No object arrays. Record the commands actually accepted for execution at the final step boundary, **not** a second copy of the decoder log. If the execution boundary is not instrumented, this check is unavailable.

```text
requested.npy
original_decoded.npy    original_applied.npy
xyz_decoded.npy         xyz_applied.npy
rot_decoded.npy         rot_applied.npy
both_decoded.npy        both_applied.npy
```

Return code 0 means exact bytes for these controls only. Code 1 reports a mismatch, including changes that a later layer canceled. First positions are one-based. Code 2 is invalid or unavailable evidence. `distinguishable_tapes < 4` means not all four expected commands differ; do not infer sensitivity from an uninformative control. The measurement cannot authenticate the recording, infer movement, or award task success. Check the ZIP hash against the published value before extracting it. The included checksums help detect accidental changes, not a malicious replacement of the whole kit.

**中文。** 在新目录解压，先核对公开包摘要。`verify` 用标准库复算公开对照，`measure` 需 NumPy，只查本机离线记录，不发动作、不上传数据。不得连接真实机器人。两套来源分别使用相同的 63 个起点，两档精度共享原样，不相加。四位顺序是原样、仅平移、仅旋转、共同改变；`1110` 是两组单独改都能过、合起来才失败。轨迹固定，不是扰动后重新推理的成绩。

用同一份真实请求记录，每组分别记录实际解码值和最终执行边界接受的值，共上述九个独立文件。不能用解码日志的副本替代执行采集。输入为小端 float32、C 顺序、280×7、范围 [-1,1]；保留前 120 拍和夹爪全部字节。第 121–280 拍仅指定三通道或两组共同改变；双精度乘 7 或 127 后舍入到最近整数（平局取偶），除以同一数值再转 float32。未编辑通道保留有符号零。0 为该组字节核对通过，1 为不符（含中间错误被下游抵消），2 为证据不足或格式错误。位置从 1 开始。若四臂期望动作不互异，不能宣称能区分全部处理。实测仅核验输入文件的内容，不证明采集可信、物理状态一致或任务成功。
