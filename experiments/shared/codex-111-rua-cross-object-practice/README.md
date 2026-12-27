# Can a tool agent reuse a successful recovery on a different object?

Recount with `python scripts/vla_diag_rua_audit.py`, or run `card111.py` here.
The [registered design](../2026-12-27-codex-111-rua-cross-object-practice.md)
uses the [100](../codex-100-rua-atlas-8b-live/README.md) Qwen3-VL-8B agent,
not the official ASPIRE implementation. All eight layout-0 examples were
split by requested object. Each four-example note includes one successful
interrupted retry and one failed interrupted retraction. Labels were either
shown or replaced by `?`; no Exam runs were used to select examples.

For each of 24 original conditions on layouts 2–4, replay the original first
240 ticks and two decisions. Change the note at the recovery decision, run
40 further ticks under the selected tool, then ask the model to declare the
outcome. Compare all four forks with the original no-note run. These are
96 conditional continuations, **not** 96 new autonomous tasks. Their 192
fresh calls and 96 independent physical replay checks are bound to the
[ledger](branches.json.gz). Private images and actions are not required to
recount receipts, but are not reconstructed by the offline check.

| Note | Normal strict | Interrupted strict | Unneeded retry | Both choices appropriate | DONE and strict | False DONE / DONE |
|---|---:|---:|---:|---:|---:|---:|
| None (reused) | 12/12 | 5/12 | 2/12 | 3/12 | 3/24 | 0/3 |
| Same, hidden | 12/12 | 6/12 | 8/12 | 0/12 | 12/24 | 0/12 |
| Same, shown | 12/12 | 5/12 | 6/12 | 0/12 | 14/24 | 1/15 |
| Other, hidden | 12/12 | 4/12 | 4/12 | 1/12 | 10/24 | 0/10 |
| Other, shown | 12/12 | 3/12 | 4/12 | 0/12 | 10/24 | 3/13 |

Both appropriate means retract after a normal release **and** retry after
interruption on the corresponding paired condition. More correct declarations
do not imply more recoveries. Compare shown vs hidden within each source:
with the same action and physical end, three of 21 same-object reports changed,
all to correct DONE. Three of 23 cross-object reports changed, one to correct
DONE and two to false DONE. These matched-end subsets are descriptive.
See [card](card.json) for all action changes, losses, times and object splits.

The examples differ in more than object identity. Each shown arm used 22,656
input tokens vs 22,464 when hidden. One scene graph, three related test starts,
two objects, and a known source with positive examples do not establish general
transfer, unseen-object performance or an isolated effect of positive examples
relative to [107](../codex-107-rua-frozen-feedback-recovery/README.md).
