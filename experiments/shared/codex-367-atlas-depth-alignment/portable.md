# Reciprocal tabletop alignment / 只推点名物体，让两件物体前后齐平

Python 3.10+，仅需标准库。这个小包给评测宿主使用，提供合格的双向请求、BDDL、逐拍裁判和一个真实的特权控制示例。**不含模拟器、资产、策略或模型分数**。先用发行记录独立核对 ZIP 的 SHA-256，再解压；命令中的 `CATALOG_SHA256` 换成同一发行记录提供的 `catalog.json` 摘要。不要把旁物、角色、控制标签或这些文件暴露给被测者。

```sh
python -B -I -S align.py --pin CATALOG_SHA256 --list
python -B -I -S align.py --pin CATALOG_SHA256 --export 0 0 test-a
python -B -I -S align.py --pin CATALOG_SHA256 --export 0 1 test-b
python -B -I -S align.py --pin CATALOG_SHA256 --judge example.json
```

Both folders describe the **same** start. The first instruction names butter as the movable object, the second names chocolate pudding. Only `instruction.txt` and permitted sensors go to the policy. Keep `generated.bddl` and `binding.json` with the host. The demonstration moves the butter; both readings satisfy the symmetric relation, but only the first is a strict success. The other reading is diagnostic, never an extra trial. An unqualified pair cannot be exported. Never change a seed to fill a hole.

## Collect your own observations

This package is the compiler and judge, not an environment launcher. Use the full repository's `experiments/shared/codex-367-atlas-depth-alignment/run367.py` and `codex-213-atlas-slide-handoff/run213.py:Monitor` as source references for instrumentation, **not** to reissue the commissioning controls. Preregister your own participant, keys, freeze, camera profile and protocol. Use one native reset with the specified seed, 30 neutral steps, the registered 11-sample gate, the exact 30-state and final-state commitments and native initial 256×256 front/wrist views. A pixel mismatch, missing measurement or unknown dispatch is not a zero or permission to retry. Do not substitute catalog values for observations. No comparison across unqualified renderer profiles.

Write a JSON object with exactly `binding`, `wall_ns` and `signals` as in `example.json`. The binding must match the compiled task and the **measured** reset. The host records positive elapsed control nanoseconds below 120 s and 280 ordered post-step rows at 20 Hz. For each row record 16 integers in this order:

- Three blocks `[dx_um, dy_um, dz_um, tilt_mdeg]` for A, B and the bystander mug in **fixed** order, irrespective of the request. Use center displacement from the settled origin and unsigned angle of the local gravity direction from its original value. Round to nearest micrometre and millidegree. Never swap the raw channels for role 1.
- Robot contact mask (A=1, B=2, mug=4), finger mask (two bits per body, left=1, right=2, shifted by 0/2/4 bits), original support mask (same bits as robot contact), and nominal BDDL region mask for A and B. The final field is auxiliary, not the score.
- In the binding, `gap_um` is **initial x of B minus initial x of A**, not unsigned separation or nominal slot distance. Positive x is away from the robot base.

Use `--judge my.json` to inspect the ordered request and the counterfactual. The assigned strict result requires the correct target, held alignment, supported release, contact progress and whole-path safety. `low_impact` only relaxes incidental protected-object contact to two ticks in total. The first window is indexed by its one-based final tick. No host-supplied score, privilege or terminal declaration enters the judge. A locally consistent JSON file does not attest that the host actually observed it. Independent full physical replay is still required. This is one family of tasks, not a collection of new rooms.
