# When did a successful path stop being available?

[Registration](../2026-12-31-codex-323-rua-decision-limits.md) · [Participant reader](../../../scripts/vla_diag_rua_decision_limits.py) · [Independent recount](recount323.py) · [Machine-readable results](transfer.json) · [Matched physical controls](../codex-293-rua-split-repair/README.md)

**Only one of the boolean supervisor's 305 strict misses could have been fixed by changing the second reply alone.** For 190 positions, none of the four measured continuations met the strict criterion. In 114 more, the first choice had already removed every successful continuation. The last miss was a tie at the second question. This is a bound within the fixed skills and horizon, not a claim that another controller could not do better.

**中文速读**：同一 8B 权重的布尔接口和具名技能接口分别严格完成 279、277 个位置。四种接续都不成立的 190 个位置不能直接记作上层选错。第一步选完后，两个去向都已无法满足目标的额外位置分别为 114、117。增加“实际搬运与排他支撑”要求后，这一项分化为 113 和 280。不重新计分，不把上层选择当作底层技能，也不把这个差异解释为训练或架构的原因。

## Every position exactly once

Same 146 resets × two first deliveries × two opposite goals. [Two earlier live interfaces](../codex-311-rua-live-interface-pairs/README.md) on Qwen3-VL-8B-Instruct. Each position has four matched paths, wait/retry A × tray/basket B, with equal 840-tick budgets. Both queries allow an explicit abstention. Read left to right: count a failure only at the **first** point at which no measured path remains. A later abstention cannot lose a path that was already unavailable. Each interface recorded one second abstention, at different positions. Neither had a first abstention.

| Outcome / interface | No arm passes | First abstention with path | First action closes both routes | Second abstention with path | Second route loses a path | Finished | Total |
|---|---:|---:|---:|---:|---:|---:|---:|
| Strict / boolean | 190 | 0 | 114 | 1 | 0 | 279 | 584 |
| Strict / named | 190 | 0 | 117 | 0 | 0 | 277 | 584 |
| Transport witnessed / boolean | 191 | 0 | 113 | 1 | 0 | 279 | 584 |
| Transport witnessed / named | 191 | 0 | 280 | 0 | 0 | 113 | 584 |
| Low impact / boolean | 192 | 0 | 113 | 1 | 0 | 278 | 584 |
| Low impact / named | 192 | 0 | 116 | 0 | 0 | 276 | 584 |

The named supervisor chose retry throughout. A strict finish can lack the required transport witness. Having a path in this table is **not** a test of selective recovery. See the [paired feedback test](../codex-313-rua-required-switch/README.md) for cases in which both branches require different actions.

## How much can the first decision do with less information?

Fix B to the user's requested route for this table only. For each group with identical permitted inputs, add the larger of the wait-success and retry-success counts across that group. Repeat with each information restriction. This is an **in-sample hindsight upper bound** for a stateless deterministic first action, not an evaluated policy. Text-only means exactly the user instruction; images-only means the ordered RGB pair. The second route is supplied separately in all columns.

| Outcome, out of 584 | Always wait | Always retry | One global choice | Text only (84 keys) | Images only (292 keys) | Both (584 keys) | Per position |
|---|---:|---:|---:|---:|---:|---:|---:|
| Strict | 280 | 277 | 280 | 350 | 283 | 394 | 394 |
| Transport witnessed | 280 | 113 | 280 | 286 | 282 | 393 | 393 |
| Low impact | 279 | 276 | 279 | 348 | 282 | 392 | 392 |

For strict placement, the gap between a text-only lookup and choosing separately for every position is 44. For witnessed completion it is 107. The witness requirement changes **which inputs can distinguish beneficial interventions**, not just the attainable total (394 vs 393). All joint keys here are unique: the joint bound is achievable by memorizing this panel. None of these numbers proves actual grounding or generalization. Keeping the observed first decisions and supplying only B's requested destination would add one finish to the boolean run and none to the named run, with no losses, for each endpoint. No live answer was changed.

## Recompute or use your own completed run

```sh
CLI=scripts/vla_diag_rua_decision_limits.py
python -B -I -S "$CLI" --example
python -B -I -S -m unittest discover -s experiments/shared/codex-323-rua-decision-limits
python -B -I -S "$CLI" --ledger "$OUT/ledger.json" --plan "$PLAN" --seal "$SEAL"
```

The first command rechecks both complete runs, original interface and switch audits, then independently reconstructs all four outcomes from recorded streams. Digest of the resulting canonical JSON object: `63e0c9c8784f4903ebfb8894d81f54605916415e8ad9df0ed652bcaa5769d6c5`. Python 3.10+, no GPU, new inference or simulation. The third command accepts a complete [original](../codex-301-rua-live-entry/README.md), [fresh](../codex-305-rua-live-camera/README.md) or [four-table](../codex-322-rua-tabletop-participant/README.md) host ledger. Use the externally registered plan digest and externally saved SHA-256 of the canonical uncompressed ledger object without trailing LF. The dedicated four-table 8B enrollment also requires `--worker` and `--worker-seal` as in its host guide. A generic host record does not establish the backend identity. Do not use this reader to certify a worker's claimed success, hidden observations or architecture. Panels must be reported separately.
