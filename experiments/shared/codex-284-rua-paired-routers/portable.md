# Paired visual supervisors / 双物委托的选择与执行

Check the ZIP digest supplied outside this archive, then extract once into a
fresh folder. No GPU, network, simulator or third-party package is required
for the archived checks. Python 3.10+:

```sh
python -B -I -S verify.py
python -B -I -S verify.py --json
```

第一条并排打印两款上层在相同输入上的结果，第二条含开发组、跨组合组和证据摘要。
`selected` 为是否选对工具，`strict` 为**实测工具轨迹是否满足用户目标**。两者的分母
均含无效选择。`split_selected` 和 `split_strict` 要求同一分送指令在原位与交换布局
均通过。`split_intended_tool` 是在每个初态都选正确工具时，两布局都能做成的意图数；
`switch_rescue` 是失败后回到原初态改为正确选择时可过的数量，**没有现场重试**。
`no_measured_solution` 仅表示四个固定工具都未通过。请勿把静态组合当作在线闭环。

## Detailed controls

- `python -B -I -S paired.py` — 8B choices, paired 2B/8B counts. In `contrast`,
  `first_only` is 2B alone, `second_only` is 8B alone. The menu named `both`
  requires the same evaluation unit to pass **both** alias maps. Both maps are
  mandatory, not alternative attempts. `eight` refers to all four goals on
  both layouts at one start. `neither` includes ties and partial successes.
- `python -B -I -S joint.py` — 8B fixed-tool results and same-seed cache fault
  injection. `python -B -I -S physical.py verify --json` gives 2B physical
  results. `python -B -I -S fault.py` gives 2B fault controls. The negative
  control does not mean the main evaluation actually delivered stale images.
- `python -B -I -S views.py` — retained front only, wrist only, both and neither
  for **2B only**. Losing the front also removes the stated left/right frame.
  A change in selection is not necessarily a correction.
- `python -B -I -S recount.py` — independent 2B physical recount. The combined
  verifier also checks the 8B branch mapping directly from the recorded scores.

Each stateless decision receives a prompt and two 256×256 RGB images. The
four choices send the left/right objects to tray or basket; ties stay INVALID.
The lower-level geometry controller uses privileged state unavailable to
both supervisors. The original layout was preselected for physical witnesses.
The four tools each ran once per layout; all subsequent combinations reuse
those recordings. A failed alternative is not proof of impossibility. These
are simulation-based controls, not new end-to-end VLAs or real robot results.

## Connect a supervisor

Use `router-guide.md` for the worker format and `physical-guide.md` for the
archive check and `physical.py grade`. Existing sealed files need no new
model calls. A new worker requires an authorized matching image source; the
package supplies no raw camera data, commands, model weights or credentials.
`frames.py plan dev` is evaluator-only metadata. It cannot supply pixels.
A file called `router8_pin.json` is only a public revision and integrity
manifest. Never send the evaluator's files or digests to a participant.
