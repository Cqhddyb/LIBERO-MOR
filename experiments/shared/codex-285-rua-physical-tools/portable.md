# Paired physical tools / 选择与执行分开验收

Python 3.10+, standard library. Check the ZIP SHA-256 against the separately
provided value before extracting. Run inside a fresh extraction directory:

```sh
python -B -I -S physical.py verify
python -B -I -S physical.py verify --json
python -B -I -S recount.py
python -B -I -S fault.py
```

第一条输出每个菜单的简表；第二条输出完整 JSON。`recount.py` 用时间点集合和
原始四项分数独立重计，不调用模型。`fault.py` 检验静态图像缓存的**人为负对照**，
不代表实测模型收到错图。先看 `transfer.menus.forward.real`，再看反转菜单与
恒灰对照。不要选较优菜单。`total` 逐机会计数，`pairs.split` 要求同一句分送
指令两个物理布局都过。`all_eight` 还要求四条指令都过。分数来自**离线组合**，
不是在线实机结果，不能把上层等待和模拟秒数相加当作部署速度。

## Evaluate a new stateless supervisor

The package has **no camera images, weights, raw command tapes or simulator**.
If you have no original frames, the four commands above still work. To test a new
worker, use your own matching frames. `python -B -I -S frames.py plan dev` lists
the evaluator-only sources. With two authorized 281/282 capture roots and NumPy,
`python -B -I frames.py pack dev --archive dev.zip --roots original exchanged`
exports a fresh image-only ZIP; alternatively create it as in `router-guide.md`.
Never provide plans, file paths, masks, reset hashes or physical evidence to a model.

```sh
python -B -I -S frames.py check dev --archive dev.zip
python -B -I -S router.py run dev PROFILE dev.zip new-dev python -B example283.py
python -B -I -S physical.py grade dev PROFILE new-dev/answers.json SEAL
```

Replace `example283.py` (always A) with a trusted JSONL worker. Replace `PROFILE`
with the participant's precommitted 64-character SHA-256, and `SEAL` with the
independently saved output digest printed by `run`. Use the exact same profile
for `transfer` after development is sealed, with a fresh archive and output
directory. Never reissue a missing or uncertain request. A **previously sealed**
283-format response file is sufficient: run only `grade`. The host verifies
receipt bindings, not the participant's identity or access controls. Do not
count the cached branch lookups as new simulations or policy calls.

## Reading the card

`selection` measures whether the chosen tool is correct. `offline` looks up
that tool's actual trajectory on that exact layout and recomputes the **user's**
requested predicates and bystanders, even if a different tool was chosen. Tools
have privileged geometry; the router only gets text and two RGB views. The
original layouts were preselected for successful demonstrations. No layout is
removed for a new execution failure. Four assignments, two layouts, identical
fixed tools, 560 ticks at 20 Hz. `T` means tray, `B` basket, left then right.

- `strict / n`: both predicates and no monitored finger contact for every one of
  the last ten ticks. Invalid choices stay in `n` but not in `executed`.
- `correct_success`, `correct_failure`, `wrong_success`, `wrong_failure`, `invalid`:
  a disjoint partition. A task may in principle succeed despite a wrong tool.
- `switch_rescue`: an unsuccessful or invalid choice whose intended tool succeeded
  **from the initial state**. `invalid_rescue` is the invalid subset, not another
  group. `loss_if_correct` counts the opposite change. `other_only` counts failures
  for which a different, unintended tool but not the intended one succeeded.
  None is an observed retry from a failure state.
- `lost / first_strict`: endpoint loss after reaching ten consecutive strict ticks.
  `strict20 / followed`: remained strict for the 20 ticks **after** that first
  completion, if observable. Zero denominator is missing, not zero success.
  `other_run3 / executed` checks three consecutive ticks of bystander finger
  contact, not unrestricted collision or a complete low-impact measure.
- `correct_tool_strict` and `any_tool_strict`: outcomes of the requested tool and
  of an oracle choosing any of the four measured tools. Neither establishes
  feasibility or impossibility beyond this finite repertoire.
