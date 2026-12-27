# When a planner names the package correctly, does it make the right move?

[Registration](../2026-12-28-codex-170-rua-name-to-action.md) · [Input sessions](../codex-168-rua-held-object/README.md) · [Rule](rule170.py) · [Paired records](card.json)

On the eight living-room transfer grasps where the 2B planner named the
package correctly in **both** option orders, it selected the right action
**15/16** times when it should open, but only **2/16** times when it should
keep its grip. The two groups are the same eight images, with the same
choices and opposite requests. Naming alone misses this asymmetry.

This is a follow-up analysis of published replies from two Qwen3-VL-Instruct
workers. It adds **no inference, simulation or demonstrations**. The naming
and action questions were independent; the action question did not contain
the planner's earlier answer. The analysis cannot identify a hidden reasoning
step or attribute a failure to training or architecture.

## What the evaluator changes

Each grasp has two naming replies, one per ordering of the two packages, and
four action replies, crossing the requested package with the order of the
two actions. Grade the action replies against the original verified physical
branches. Then try a deterministic host rule on the **same worker's** two
naming replies, not on the true label:

1. Decode both menu orders. If either reply is invalid or the names differ,
   abstain for that grasp. Do not fall back to the worker's action.
2. If the agreed name matches the requested package, open in place and lift;
   otherwise delegate the lift without releasing.
3. Compare to the same physical branches. Count abstentions as unanswered on
   the original schedule, not as executed failures. Report coverage as well
   as correct answers. A prediction that never answered has undefined
   accuracy conditional on answering.

## Paired results

`Worker` is the original action answer, **not** a Direct-only controller.
`Rule` is the projection above. A gain changes an incorrect or unanswered
choice to correct; a loss changes a correct one to wrong or unanswered.
`Pairs` requires the rule to pass all eight action checks for two packages
at the same layout and landing. Two main-table states have no counterpart.

| Split · planner | Worker | Rule | Answered by rule | Gained | Lost | Pairs |
|---|---:|---:|---:|---:|---:|---:|
| Living transfer · 2B | 33/64 | 32/64 | 32/64 | 15 | 16 | 2/8 |
| Living transfer · 8B | 31/64 | 8/64 | 8/64 | 4 | 27 | 0/8 |
| Main · 2B | 10/24 | 24/24 | 24/24 | 14 | 0 | 2/2 |
| Main · 8B | 12/24 | 12/24 | 12/24 | 6 | 6 | 1/2 |
| Living development · 2B | 8/16 | 4/16 | 4/16 | 2 | 6 | 0/2 |
| Living development · 8B | 9/16 | 0/16 | 0/16 | 0 | 9 | 0/2 |

All losses here came from abstentions. The workers never agreed on a wrong
name in these RGB cases. **That is not guaranteed**: the gray 2B control
agrees on a constant name, answers 64/64 transfer questions and gets only
32/64 correct, with no complete pairs. The gray 8B control abstains on all
64. Six distinct gray responses per model are reused across the states.

The rule's accuracy among answered RGB questions therefore hides large
coverage differences. Even where both names were right, neither worker got
all four original actions right at a single state. On the main table, 8B
chose to retain the package in all 24 action checks. Its unchanged total
conceals six gains and six losses. For 2B the main-table change from 10 to
24 correct is confined to six supplied grasps, not 14 recovered episodes.

### What if we use just one of the names?

Keep both alternatives side by side. The first order lists chocolate pudding
first, the second lists cream cheese first. For living transfer, 2B gives
**44/64 and 52/64**, and 8B gives **40/64 and 32/64**. On the main table
these are 24/24 and 24/24, and 24/24 and 12/24 respectively. These are not
independent trials. By construction, each correct single name produces four
correct projected actions. Do not pick the better order after seeing results
or rank this host-assisted rule against a planner. The rule gets a structured
request and two naming answers; it does not solve conditional language.

## Use with an external worker

From the repository root, Python 3.10+, NumPy and Pillow:

```sh
D=experiments/shared/codex-170-rua-name-to-action
python "$D/card170.py"
python -m unittest discover -s "$D"
# After running and verifying the held-object worker once:
python scripts/vla_diag_rua_held.py decompose "$WORK/held/answers.json" "$WORK/paired.json"
```

Use the [held-object guide](../codex-168-rua-held-object/README.md#verify-and-connect-a-new-worker)
for packet verification. `decompose` checks the full frozen schedule but cannot
authenticate who produced a submitted answer file. It never calls the worker.
`by_name` stratifies original actions by naming status. Each `cases` row is
keyed to an existing grasp. Read the two menu orders for pudding, then the two
for cream cheese. `R` means release, `K` means keep; `+` correct, `x` wrong,
`-` unanswered. Group correlated decisions by layout, not by button presses.
