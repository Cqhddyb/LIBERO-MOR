# Did the correct delegation return when due?

[Protocol](../2026-12-29-codex-259-rua-handback-obligations.md) · [Portable checker](../../../scripts/vla_diag_rua_handback.py) · [Recount](card259.py) · [Evidence and controls](card.json)

A controller may hand back every grant and still leave **no time for another action**.
A duplicate return can also hide a missing one. Use two different checks depending on
what the host actually recorded.

## Recount a measured fixed-block control

From the repository root, Python 3.10+, standard library only:

```sh
D=experiments/shared/codex-259-rua-handback-obligations
python -B -I -S "$D/card259.py"
python -B -I -S "$D/test_handback.py"
```

The [original serial and four-instance runs](../codex-229-rua-live-fleet-parity/README.md)
used 280 physical ticks and exactly one grant per 20-tick skill block. The independent
reader reconstructs the block schedule from the underlying action tree. The new check
counts the multiset of actual return ticks **inside each episode**, against the ends of
those blocks. Direct blocks create no obligations.

| Original split and mode | Episodes | Exactly once at due tick | With ticks left | At the final tick |
|---|---:|---:|---:|---:|
| Development, serial | 8 | 108/108 | 100 | 8 |
| Development, four instances | 8 | 108/108 | 100 | 8 |
| Transfer, serial | 32 | 432/432 | 400 | 32 |
| Transfer, four instances | 32 | 432/432 | 400 | 32 |

All terminal returns are valid. Having ticks left does not prove that the agent
actually issued another command or could meet a wall deadline. There are **no
individual grant IDs in the historical return arrays**. The host's original
wrong-slot rejection checks remain separate; this recount cannot retroactively
verify each callback identity. These are repeated measures under a rule, not new
policy runs, independent reliability trials or an estimate of deployment safety.

## Check your own exact-tick adapter

Copy only `scripts/vla_diag_rua_handback.py`. The example below is **synthetic**;
replace the plan and record the ledger independently in your host. Keep the
commitment outside the agent and the ledger producer. The SHA binds the plan;
it is not a digital signature or proof of truthful logging.

```sh
V=scripts/vla_diag_rua_handback.py
python -B -I -S "$D/card259.py" --example  # prints the two example objects
PIN=$(python -B -I -S "$V" freeze plan.json)
# Run your own host here. Append a receipt only on an observed control return.
python -B -I -S "$V" grade plan.json ledger.json --pin "$PIN"
```

Example `plan.json` (a separate, one-episode example):

```json
{"schema":"rua-exact-handback-v1","episodes":[{"episode":"e0","slot":0,"budget":6,"grants":[{"grant":"g0","start":0,"due":2},{"grant":"g1","start":4,"due":6}]}]}
```

Corresponding `ledger.json` (replace `PIN` with the value printed above):

```json
{"plan":"PIN","coverage":[{"episode":"e0","through":6,"issued":["g0","g1"]}],"returns":[{"episode":"e0","slot":0,"grant":"g0","tick":2},{"episode":"e0","slot":0,"grant":"g1","tick":6}]}
```

* Use a unique episode ID on **every reset**, even when reusing the same slot.
  All grant IDs must be unique across the entire panel. These IDs are evaluator
  records, not active capabilities. Ticks are completed physical actions, not
  inference calls. A grant starts after `start` actions and must end exactly at
  `due`. Disjoint intervals may touch. Gaps are not delegated. A direct-only
  episode uses an empty grant list.
* Record the granted prefix in issue order and the inclusive `through` tick up to
  which callbacks are fully observed, including any at the endpoint. Log the
  **receiving** episode and slot plus the original grant ID; do not reconstruct
  IDs from arrival order. Every scheduled episode needs coverage. A broken log
  with unknown observation extent must be withheld, not filled with zeros.
* `rate_among_due` counts exactly one correctly bound, on-tick return per observed
  obligation. See `by_grant` for the first applicable class: unissued, not yet due,
  missing, duplicate, misbound, early, late, or on time. Check unexpected notices
  separately: an extra orphan can leave the rate at 1 while `clean_complete=false`.
  A truncated or incompletely issued panel or zero due denominator gets **no**
  complete verdict. A missing due return remains visible even in a truncated run.
* This protocol is for **fixed-duration controls**, not leases that may finish
  early by design. Never derive deadlines from return times. Do not pass a
  variable-duration policy through this validator or equate its early stop with a
  fault. It does not assign a task score. Use the [scheduled outcome check](../codex-256-rua-scheduled-outcomes/README.md)
  for physical results, camera time, deadlines and terminal declarations.

## Why include both checks?

In a synthetic fixture with two slots and three grants each, replacing one notice
by a copy of another leaves six messages: one missing and one duplicated obligation
leave only four exact returns. Swapping the two grant IDs at the same tick preserves
**all six timestamps**, but only four identities match. The raw receipts are never
altered by these negative controls.

## 中文接入要点

只适用于**固定交还拍**的对照。宿主预先登记每局、实例、委托编号与到期拍；独立记录实际签发、
回执到达的实例和可完整观察到的最后一拍。缺失日志不能算零。只报实际到期项的按约交还率，
另列未到期、末拍交还、身份错误及剩余拍。末拍交还是有效交还，但不能再动；还有拍也不代表
实际上再次行动。可提前结束的技能不能把最长授权时长当作固定到期拍。没有逐委托身份的历史记录
只能核对拍点。最终成败以独立物理裁判为准，不由交还率或代理声明替代。
