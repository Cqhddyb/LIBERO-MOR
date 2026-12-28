# Keep the result, call the same skill, or switch?

[Registration](../2026-12-28-codex-200-rua-three-way-delegation.md) · [Questions](inputs.json) · [Decisions](actions.json) · [Consequences](comparison.json) · [Physical evidence](../codex-199-rua-crossover-retry/README.md)

**Rotating the last line of the menu changed 11 of 46 decisions, but only four strict outcomes.** All three orders saved calls relative to always switching controllers. None reached its success count. This is a conditional projection of actual supervisor replies onto measured branches, not a new online agent run.

## Count only choices that could matter

At each real return, Qwen3-VL-8B-Instruct received the current front and wrist images and original instruction. It could preserve the last gripper command with zero arm increments (**HOLD**), start the previous controller afresh (**SAME**) or start the other one (**SWITCH**). All consume 280 more ticks without a world reset. The worker saw neither controller name, label, history, other return nor continuation results. We fixed the definitions and cyclically rotated the three output words. Answers were sealed separately from physical scoring.

| First option | HOLD / SAME / SWITCH | Gains / losses vs HOLD | Strict (46) | Successful on disagreements (11) | Selected skill calls | Uniform expectation | Balanced strict (32) |
|---|---|---|---:|---:|---:|---:|---:|
| HOLD | 23 / 5 / 18 | 3 / 2 | 23 | 6 | 604 | 22.78 | 17 |
| SAME | 27 / 2 / 17 | 3 / 1 | 24 | 7 | 504 | 22.67 | 17 |
| SWITCH | 19 / 6 / 21 | 4 / 1 | 25 | 8 | 724 | 23.00 | 19 |

* **Physical alternatives:** 17 states succeed no matter what is chosen, 18 cannot succeed with these actions, and 11 admit both a winning and a losing action. The maximum is therefore 28. Always holding gives 22, repeating the same controller 20 and switching 27. Both always-retry rules use 1,196 skill calls. Adding direct support to strict leaves all verdicts unchanged here.
* **Menu stability:** 35/46 states received one consistent choice. Of the 11 with changed choices, seven kept the same success verdict. Across menus, 22 states always succeeded, 20 always failed and four changed verdict. The 11 changed decisions and 11 physical disagreements are different sets. The 39 deduplicated gray controls were not physical states: HOLD was chosen 13/13, 13/13 and 11/13 times respectively. All 177 replies were legal.
* **Cost:** The menus allocated 10/13, 7/12 and 8/19 retries to TBD-VLA / MolmoAct2, which take 24 and 28 calls per retry. The uniform expectation randomly permutes those exact controller and hold counts across states. It is not a significance test. Total host wait for the 177 questions was 570.977 s including startup and transport; 461.759 s were inside the model worker. Never add this batch to branch clocks to infer deployment latency.
* **Scope:** The [original selection](../codex-192-rua-learned-return-check/README.md) required opposite first outcomes. The [device exclusion](../codex-197-rua-reoffer-at-return/README.md) still applies. These 23 complete requests have 22 starts, not 46 independent tasks. The 16 origin-balanced pairs are a subset. Switching is especially plausible by construction on these tasks. Do not infer a general advantage, interpret a menu effect as proof of visual understanding or choose the best order after seeing outcomes.

## Recount

From the repository root with Python 3.10+, NumPy and Pillow. Use a fresh directory. The last command is standalone; substitute `hold_first` or `same_first` to inspect the other orders. It checks the exported records, not the private actions or images.

```sh
D=experiments/shared/codex-200-rua-three-way-delegation
python "$D/actions200.py"
python "$D/compare200.py" --export three-way
python -m unittest discover -s "$D"
python -I -S scripts/vla_diag_rua_crossover.py score three-way --pin 000b878a920d4438bba5bd382486bab6be00a090f56568bf3f3455b2f96bf49b --choices three-way/switch_first.json
```

## Evaluate your own supervisor

Use [your paired return manifest and private RGB files](../codex-193-rua-portable-return-panel/README.md) at **280 ticks**. Your two first controllers must be the two available retry controllers; register which one produced each receipt in [your three-branch plan](../codex-199-rua-crossover-retry/README.md#recount-or-supply-your-own-measured-branches). Freeze both plans before collecting their results. The labels and controller identities stay on the host. The worker receives JSON lines with `text` and `rgb`, responds with `question` (digest of the visible request) and `answer` (`HOLD`, `SAME`, `SWITCH`). Only run trusted workers. Use new output paths and keep pins independently.

```sh
A=scripts/vla_diag_rua_action_panel.py
V=scripts/vla_diag_rua_crossover.py
QUESTIONS=$(python "$A" freeze my-returns --three-way)
BRANCHES=$(python -I -S "$V" freeze my-forks)
python "$A" run my-returns --three-way --pin "$QUESTIONS" --out decisions --worker python my_worker.py
# After the independent evaluator has recorded all three continuations per state:
python -I -S "$V" score my-forks --pin "$BRANCHES" --choices decisions/result/switch_first.json
```

Use `score my-returns --three-way --pin "$QUESTIONS" --answers decisions/session/answers.json --out checked` with the action panel to review saved replies without reissuing queries. Any invalid real answer withholds that menu's choice file. Never count missing evidence as physical failure or reissue an uncertain command.
