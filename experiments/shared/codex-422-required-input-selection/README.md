# Filter deployment requirements before looking at success

[Registration](../2027-01-01-codex-422-required-input-selection.md) · [Comparison without the extra requirement](../codex-421-core-held-task-selection/README.md) · [Choices, ties and deletions](profile.json) · [Standard reader](../../../scripts/vla_diag_policy_selection.py)

**一个接入条件会改变结论。** 在原来的腕相机黑屏测试里，按相同扰动条件选型的八折都选了 INTACT-zero，合计 18/40。但它的契约不消费语言。若要求模型必须接收指令，余下七个适用候选中，按黑屏条件选型仅获得 **0–1/40**，并列均匀处理的期望是 0.5 次。另两法为 2/40、1/40。不能把半次当成一次真实执行，更不能说同一模型少了 17.5 个成功。改变的是可选集合。

**Timing is different.** Requiring language leaves nine Pace candidates. Matched Lockstep selection yields 7/39 held-out Pace hits; measured Pace selection yields 28/39. Even with π0.5 removed *before recalibrating the selectors*, the two rules yield 7 and 19. Removing MolmoAct2-LIBERO instead leaves 14.5 expected hits under Lockstep selection versus 28. Over all nine single deletions the timing advantage is 12–22 expected hits. It is not solely a comparison of one fast and one slow policy. This checks the registered systems, not architecture speed or other hardware.

### Decisions under the language requirement

M = models eligible for the probe **and** declaring language consumption; N = held requests. Columns give expected strict hits under General clean, Matched baseline, and Specific target-condition selection respectively. The second triple excludes the entire held suite from every rule. `—` means no remaining calibration suite. No new trials. Values round to two decimals. Exact fractions and choices are in [profile.json](profile.json).

| Deployment condition | M | N | Hold out task: G / M / S | Hold out suite: G / M / S |
|---|---:|---:|---|---|
| Spatial change | 9 | 55 | 33 / 17 / 33 | 33 / 26 / 33 |
| Changed request | 9 | 80 | 43 / 51 / 51 | 43 / 51 / 49.50 |
| Swap + changed request | 9 | 25 | 17 / 4.67 / 13 | — |
| Object displacement | 9 | 40 | 26 / 16 / 26 | 24 / 17 / 26 |
| Grasp slip | 9 | 40 | 31 / 30 / 30.50 | 33 / 30 / 27.50 |
| Background mask | 9 | 40 | 34 / 33 / 36 | 31 / 31 / 36 |
| Target mask | 9 | 40 | 25 / 29 / 27.83 | 29 / 29 / 29.33 |
| Wrist blackout | 7 | 40 | 2 / 1 / 0.50 | 1 / 1 / 0 |
| Proprioceptive offset | 6 | 40 | 32 / 30 / 29.50 | 27 / 27 / 32 |
| Transient occlusion | 9 | 35 | 25.50 / 27 / 27 | 18 / 27 / 27 |
| Subgoal interruption | 9 | 25 | 16 / 15.33 / 13 | — |
| **Separate: 20 Hz Pace** | 9 | 39 | **6 / 7 / 28** | **8 / 8 / 28** |

**Example of a tie.** On the held milk task with the wrist view removed, MolmoAct2 and TBD-VLA tie on the other tasks. On milk they get zero and one hit. The fold expectation is ½, not the best of those policies on each start. The other seven folds all score zero. For timing the matched comparator is Lockstep, not the Core clean score. See the [decision rules](../codex-421-core-held-task-selection/README.md).

### Remove each eligible candidate in turn

For each omission redo every held-task decision. The endpoints below are extrema of **expected net hits** (Specific minus baseline). The triples count positive / zero / negative changes over omitted candidates. Missing-candidate names and the underlying three totals are in `leave_one_out`. The sets overlap strongly: this is sensitivity to membership, not confidence intervals or independent replications.

| Condition | vs Matched: range | + / 0 / − | vs General: range | + / 0 / − |
|---|---:|---|---:|---|
| Spatial change | 0.50 … 16 | 9 / 0 / 0 | 0 … 3 | 1 / 8 / 0 |
| Changed request | 0 … 3.50 | 1 / 8 / 0 | 0 … 8 | 8 / 1 / 0 |
| Swap + changed request | 6.90 … 12.33 | 9 / 0 / 0 | −4 … 9 | 1 / 1 / 7 |
| Object displacement | 3 … 10.50 | 9 / 0 / 0 | 0 … 6.50 | 1 / 8 / 0 |
| Grasp slip | −1.50 … 4.50 | 7 / 1 / 1 | −1 … 3 | 2 / 0 / 7 |
| Background mask | 0 … 4 | 8 / 1 / 0 | −1.50 … 2 | 7 / 1 / 1 |
| Target mask | −1.17 … 5 | 2 / 0 / 7 | 0.83 … 28.50 | 9 / 0 / 0 |
| Wrist blackout | −1.50 … 3 | 2 / 0 / 5 | −1.50 … 3 | 1 / 1 / 5 |
| Proprioceptive offset | −2.50 … 7 | 2 / 0 / 4 | −2.50 … 7 | 1 / 1 / 4 |
| Transient occlusion | 0 … 1.50 | 1 / 8 / 0 | 0 … 7 | 8 / 1 / 0 |
| Subgoal interruption | −3.50 … 1 | 1 / 0 / 8 | −3 … 5 | 1 / 1 / 7 |
| **Separate: Pace** | **12 … 22** | **9 / 0 / 0** | **7 … 22** | **9 / 0 / 0** |

### Reproduce

```sh
D=experiments/shared/codex-422-required-input-selection
python -B -I scripts/vla_diag_policy_selection.py --example --require-language --text
python -B -I "$D/sensitivity422.py"
python -B -I -S "$D/audit422.py"
python -B -I "$D/test422.py"
```

From the repository root, Python 3.10+ with NumPy. The independent audit needs only the standard library. The unconstrained 421 result must still match byte for byte. The two exclusion masks in the JSON can overlap: `nc` for probe applicability and `missing_language` for deployment eligibility. Neither is a failure. Do not infer language grounding just from the input flag. This follow-up was designed after seeing the unconstrained wrist result.

To compare your own complete runs: `python -B -I scripts/vla_diag_policy_selection.py --core RUN_A RUN_B --require-language --text`. Supply actual distinct verified Core directories. No cross-stack merging. Fewer than two eligible models withholds the comparison. Omitting the flag preserves the original behavior. Local Core does not include Pace or the historical deletion analysis.
