# Does the skill that worked for this name still work at another table?

[Registration](../2026-12-29-codex-250-rua-target-transfer.md) · [Original matched sessions](../codex-182-atlas-molmo-workspaces/README.md) · [Input-only roster](plan.json) · [Transfer evaluator](../../../scripts/vla_diag_rua_transfer.py)

This is a **one-delegation, offline control**. Think of a dispatcher with two skills and a notebook of previous outcomes. For a test instruction it can choose one whole measured execution. It cannot combine their actions, observe how a run starts, change its mind or see a test result. This tests what target-specific feedback buys a simple dispatcher, not an online agent or a third VLA.

## Two views of the same decision

Each start supplies four instructions: the first object to the plate or the second receiver, then the second object to each. We require both 280-tick lockstep executions per instruction, with the same start and both initial camera commitments. Left is TBD-VLA; right is MolmoAct2. Within a transfer pair the physical workspace changes but the layout number, names, bystander and four instructions match. Geometry and images need not remain identical **between** workspaces.

1. Train on `main` and test on `living` (30 groups), separately train on `kitchen` and test on `study` (32 groups). These provide 248 primary decisions across 62 starts. Reverse both arrows as a sensitivity check. Each request now supplies a source example for the other direction: **do not pool directions**.
2. For each object pair, remove both full target names from all source requests. Use only the remaining eight names on that route. For each destination count strict wins, choosing the left skill on equal totals. No model sees a slot number, physical key, image, pose, reference answer or test history. A held-out name can share words with other names.
3. Add two source instructions, one per destination, with both skills' strict bits. If exactly one skill passed for this sentence, prefer it next time this exact sentence occurs. Otherwise keep the destination default. The evaluator supplies these examples in three ways: the **partner's** two examples (requested name withheld), the **requested** name's examples (matched), or the partner's feedback incorrectly attached to the requested name (misbound). Each arm gets the same amount of supervision. Roles rotate by test question; this is not one deployed model. In particular the withheld arm uses the destination default by construction.
4. The exam supplies the prompt alone. The evaluator joins the chosen index to an outcome **after** routing. Only one policy passing is an opportunity for meaningful selection. If both fail, this pair of recorded trajectories offers no successful choice; the task is not necessarily impossible. If both pass, selection cannot increase strict SR but can still change time or contact quality.

## Recreate the roster

```sh
D=experiments/shared/codex-250-rua-target-transfer
P=7ffe8f43d116769fa320e70808da8740a6caa631ac6d5400e048607192b5891f
python -B -I -S scripts/vla_diag_rua_transfer.py "$D/plan.json" --pin "$P"
python -B -I -S "$D/test_transfer250.py"
# Full source verification: Python 3.10+, NumPy, Pillow, new local output directory.
python -B experiments/shared/codex-182-atlas-molmo-workspaces/card182.py --export fresh-182
python -B "$D/plan250.py" fresh-182
```

The small check validates the roster against the registration, **not** the original physical execution. [The parent reader](plan250.py) rechecks four full bundles before joining the original profile and same-layout gates. In the plate/basket route, 20 missing-room, 28 changed-layout and 12 off-profile or unknown-profile slots were excluded in that order. In the plate/tray route these counts were 40, 4 and 8. There were no partial matched quartets. Background sizes range from 88 to 100 and 100 to 110 source instructions respectively, before the two examples. These folds overlap. The evidence describes what the **dispatcher** was told about targets, not pretraining, visual novelty or whether a low-level skill had previously manipulated them.

## What changed on the 248 primary requests?

**Correct and incorrect feedback gave the same total, 56/248.** Their successes did not change in the same way. Relative to withholding the requested name, matching its feedback gained seven and lost six; incorrectly attaching the partner's feedback gained four and lost three. Both changed 39 choices, with the same number of calls. The matched arm solved 16 of 30 distinct instructions at least once, the misbound arm 15. Equal strict totals do not validate a routing rule.

[Decisions, frozen first](choices.json) · [Matched evidence](outcomes.json.gz) · [Full card](card.json) · [Independent recount](independent250.py)

| Choice | Strict / 248 | Picked the only successful skill / 62 | Tolerant / 248 | First pass / 248 | Held 20 more / observable | Lost at end / ever strict | Meanings / 30 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Target withheld | 55 | 50 | 55 | 9 | 54/55 | 2/57 | 15 |
| Matched | 56 | 51 | 55 | 10 | 53/55 | 2/58 | 16 |
| Misbound | 56 | 51 | 56 | 11 | 55/56 | 2/58 | 15 |
| Always TBD-VLA | 8 | 3 | 8 | 5 | 8/9 | 1/9 | 2 |
| Always MolmoAct2 | 64 | 59 | 64 | 9 | 62/63 | 2/66 | 16 |

- The two observed actions both succeeded five times and both failed 181 times. **Only 62/248 choices could change the strict verdict.** A chooser with test labels could reach 67/248: only three more than always using MolmoAct2. The matched dispatcher missed 11 of these 67. These are not estimates of the best possible controller or of achievable online performance.
- The net change of one hides opposite changes across targets. Butter went from 11/24 to 14/24 (three gains); chocolate pudding from 10/30 to 6/30 (four losses). These are descriptive examples, not separately selected tests of significance. The complete `by_target` and `by_receiver` breakdowns include all names and receivers, including zeros.
- `main` → `living`: withheld/matched/misbound passed 13/15/15 of 120. `kitchen` → `study`: 42/41/41 of 128. Positive controls copied the winner on all 35 and 39 non-tied source instructions respectively. The reverse sensitivity check had 22 and 40 non-ties: withheld/matched/misbound passed 66/69/66 of 248, with 16 both-pass, 74 discordant and 158 both-fail test cases. These directions share measurements. Neither a preference for the matched approach nor a general effect of target exposure is established.

**Execution time of the selected alternatives.** These are sums over the recorded control intervals, not the duration of a parallel job. Waiting is already inside wall time. Each row represents 3,472 simulated seconds, 20 Hz, with no measured high-level planner cost. `with_regrasp` and `with_light_contact` count tolerant completions carrying each tag, not all contact events.

| Choice | Selected MolmoAct2 / 248 | Calls | Wall s | Waiting s | With regrasp | With light contact | Other contact run ≥3 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Target withheld | 206 | 6,776 | 5,400.294 | 4,236.358 | 19 | 0 | 138 |
| Matched | 199 | 6,748 | 5,302.095 | 4,144.831 | 19 | 0 | 128 |
| Misbound | 199 | 6,748 | 5,310.070 | 4,144.586 | 18 | 0 | 138 |
| Always TBD-VLA | 0 | 5,952 | 2,689.865 | 1,526.380 | 0 | 0 | 150 |
| Always MolmoAct2 | 248 | 6,944 | 5,949.021 | 4,788.718 | 22 | 1 | 120 |

## Verify without a simulator

Use the `D` and `P` values above. The first command needs only Python 3.10+ and the four data files beside the independent reader. It regenerates all decisions and all card cells, including clock totals. It cannot verify raw motion. The last command checks the compact projection against the full verified bundles from the earlier export.

```sh
python -B -I -S "$D/independent250.py"
E=2560ab927c70994bc97cf3b519bae98f5235c50807732867725fa93184b3a1d2
python -B -I -S scripts/vla_diag_rua_transfer.py "$D/plan.json" --pin "$P" \
  --evidence "$D/outcomes.json.gz" --receipt "$E" --choices "$D/choices.json"
python -B "$D/release250.py" fresh-182
```

## Use two other skills

Register your own two [component panels](../codex-172-atlas-component-controls/README.md#score-your-own-policy) per skill and [paired workspace profiles](../codex-182-atlas-molmo-workspaces/README.md#recount-the-archived-comparison-or-score-two-new-policies). Keep the original four prompts per physical start and a complete pair of workspaces per route. Leave the example files unchanged. The portable interface is `scripts/vla_diag_rua_transfer.py`; the hard-coded pins and measured floating-point simulator deltas of `release250.py` apply **only** to this archive.

- Supply a roster with the same schema as `plan.json`: two different policy-identity digests, a parent evidence commitment, disjoint route pairs and matched groups. For each group preserve the two target names × two destinations in the order shown above. Each side has its own combined reset and camera digest, plus four pairs of distinct physical keys in left/right order. Freeze this membership before looking at outcomes. Do not preselect clean successes.
- Have the trusted evaluator attest both policies' inputs, clocks, eligibility and replays. Send it a ledger with `plan` (canonical roster digest) and `outcomes` (one record per physical key). All seven event flags are Boolean. `strict20` is Boolean if a 20-tick follow-up exists and null otherwise; validate opportunity windows against original traces. `calls`, `wall_ns` and `blocked_ns` are positive integers. Do not turn missing alternatives into failure. Canonical hashes use SHA-256 of sorted compact ASCII JSON with no trailing newline.
- Run the second command above without `--choices` to emit the reference decisions. Save these before scoring, then add `--choices` with the saved file. The decision function accepts only one source workspace's strict bits. The evaluator verifies the exact registered rule; it is not a loader for arbitrary decision files. The portable interface checks internal consistency and pinned content, not device provenance, honesty of labels, or protected execution. The archived measurement was retrospective, not a prospective blind exam.
