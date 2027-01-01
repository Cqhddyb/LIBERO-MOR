# Would a diagnostic change which policy you deploy?

[Registration](../2027-01-01-codex-421-core-held-task-selection.md) · [Every decision](folds.json) · [Ten native policies](../codex-024-b3/README.md) · [Reader](../../../scripts/vla_diag_policy_selection.py) · [Independent audit](audit421.py)

**If the policy must accept instructions**, use `--require-language`. The [restricted cohort and candidate sensitivity](../codex-422-required-input-selection/README.md) show why this matters for wrist blackout and why the timing result survives removing any single eligible candidate.

**先选模型再看留出的题。** 在 20 Hz Pace 上，按其余源任务的锁步成绩选，留出部分合计完成 **7/39**；按其余源任务的实测 Pace 选则是 **28/39**。在八个任务上七胜一平，没有并列选型。换为留整个任务族，结果是 8/39 对 28/39。反过来，子目标打断时按分项选只有 **13/25**，低于按总体干净表现选的 **16/25**。分项不是在所有条件下都更好。这里是重读已经公开的结果，不是新测的部署成绩。

### What the decision means

Suppose the evaluator knows the **operating condition**, not the outcome, for a future task. Remove one whole source task, including its five starts and **all** conditions. Each rule selects a single model on the remaining tasks and uses it for every target request in the fold. The numbers below are strict finishes **on the held-out target condition**, not calibration scores. A fold is held out from the selection rule, not necessarily from model training or benchmark development.

* **General**: best clean SR across all remaining Core tasks (19 × 5 requests for task holdout).
* **Matched**: best clean SR on the other tasks offering this probe, using the same slots and number of requests as the probe. For Pace, use the corresponding Lockstep runs, including assigned displacements.
* **Specific**: best SR on the other tasks under the target probe, or measured Pace for the timing decision.

Only candidates consuming the relevant channel are compared; all three rules have the same pool within a row. **This alone does not enforce other deployment requirements.** The wrist-blackout choice is INTACT-zero in every fold. It does not consume language. Its result cannot justify selecting it for instruction following. A model not consuming the wrist is excluded, not given a perfect score for missing wrist input. Assignment to a slip or displacement condition is not proof the event fired. A changed request is not an invariance test.

### Hold out a source task

Each row is separate. `N` counts the held requests combined across folds, `M` eligible models. Numbers are expected hits: if calibration ties, choose uniformly among the tied models once for the **whole fold**. Decimal values are rounded to two places. W/D/L counts task folds where Specific has more / equal / fewer expected hits than Matched. Ranges in `folds.json` are extremes over tie choices, not confidence intervals.

| Target | M | N | General | Matched | Specific | W/D/L |
|---|---:|---:|---:|---:|---:|---:|
| Spatial change | 10 | 55 | 33 | 17 | 33 | 6/5/0 |
| Changed request | 9 | 80 | 43 | 51 | 51 | 0/16/0 |
| Swap + changed request | 9 | 25 | 17 | 4.67 | 13 | 3/0/2 |
| Object displacement | 10 | 40 | 26 | 16 | 26 | 6/2/0 |
| Grasp slip | 10 | 40 | 31 | 28.67 | 30.50 | 3/2/3 |
| Background mask | 10 | 40 | 34 | 33 | 36 | 1/7/0 |
| Target mask | 10 | 40 | 25 | 29 | 27.83 | 3/3/2 |
| Wrist blackout | 8 | 40 | 2 | 1 | 18 | 5/3/0 |
| Proprioceptive offset | 6 | 40 | 32 | 30 | 29.50 | 1/6/1 |
| Transient occlusion | 10 | 35 | 25.50 | 27 | 27 | 0/7/0 |
| Subgoal interruption | 10 | 25 | 16 | 15.33 | 13 | 0/3/2 |
| **Separate: 20 Hz Pace** | 10 | 39 | **6** | **7** | **28** | **7/1/0** |

Why show both baselines? For displacement, the diagnostic beats matched clean by ten expected hits, but **does not beat general clean**. For the swap with a changed request, it beats the matched baseline and loses to general clean. For interruption, even the least favorable tie choices for matched clean give 14 hits versus 13 for the specific decision. Neither success nor failure of these rules identifies a mechanism.

In Pace, the specific rule always selects π0.5. General always selects MolmoAct2-LIBERO. Matched selects MolmoAct2-LIBERO seven times and pi0-fast once. This evaluates the measured policy stacks under their original budgets, not intrinsic model speed. The 39 requests include 24 clean and 15 displacement conditions; the policy is **not** reselected between them within a fold. Synthetic delays do not compete. The historical public vectors verify arithmetic, not new physics, device identity or universal hardware parity.

### Hold out a complete task family instead

All clean-only tasks in the held family are excluded too. An en dash means there is no other family with this target probe to calibrate on. Do not fill it with zero, switch to the other split or drop that fold.

| Target | General | Matched | Specific | W/D/L |
|---|---:|---:|---:|---:|
| Spatial change | 33 | 17 | 33 | 1/2/0 |
| Changed request | 43 | 51 | 49.50 | 0/3/1 |
| Swap + changed request | — | — | — | — |
| Object displacement | 24 | 17 | 26 | 2/1/0 |
| Grasp slip | 33 | 30 | 27.50 | 1/0/2 |
| Background mask | 31 | 31 | 36 | 1/3/0 |
| Target mask | 29 | 29 | 29.33 | 3/0/1 |
| Wrist blackout | 1 | 1 | 18 | 3/1/0 |
| Proprioceptive offset | 27 | 27 | 32 | 1/3/0 |
| Transient occlusion | 18 | 27 | 27 | 0/2/0 |
| Subgoal interruption | — | — | — | — |
| **Separate: 20 Hz Pace** | **8** | **8** | **28** | **4/0/0** |

### Reproduce or compare your own policies

Python 3.10+ and NumPy from the repository root; the second command only requires the standard library. The native recount validates the two releases, all cards and the paired clean references before constructing any fold. The separate audit reads original bit positions directly. The two modes below do not mix their candidates.

```sh
D=experiments/shared/codex-421-core-held-task-selection
python -B -I scripts/vla_diag_policy_selection.py --example --text
python -B -I -S "$D/audit421.py"
python -B -I "$D/test421.py"
python -B -I scripts/vla_diag_policy_selection.py --core "$RUN_A" "$RUN_B" --text
```

For the last command, supply at least two distinct complete [Core self-check directories](../../../docs/vla_diag_quickstart.md) with different names or revisions, not smoke tests. Omit `--text` for JSON. A missing applicable entry fails verification. Fewer than two eligible policies withholds that probe. Self-checks do not contain measured Pace, so this mode has **no Pace row**. It verifies files, not the truth of participant declarations. Keep the environment, data and budget comparable; do not count duplicate adaptations as additional model families.

These are retrospective decisions on an already visible cohort, not a prospective blind evaluation. Calibration sets overlap between folds. Different rows use overlapping conditions and different candidate sets: there is no pooled score or independent-fold significance test.
