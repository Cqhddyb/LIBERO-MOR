# Why a `DONE` requirement can change which agent looks better

[Study log](../2026-12-31-codex-343-rua-claim-gate.md) · [Standard-library scorer](../../../scripts/vla_diag_rua_claim_gate.py) · [Transfer card](examples/transfer-card.json) · [Rebuild](recount343.py) · [Independent check](audit343.py)

**中文结论**：在同一批 32 个请求上，2B、8B 的严格物理完成分别是 12、15；要求代理也主动报告完成后变成 12、4。2B 每次都报完成，错报 20 次；8B 只报 5 次，漏掉 11 个真正的成功。把自报加进成功门槛，仍不能单独衡量代理会不会判断任务完成。请同时看物理完成、有效自主确认、错报与漏报。

These are **the original declarations** of two bounded Qwen3-VL-Instruct agents on the same [Tree-40 conditions](../codex-137-rua-tree-real-worker/README.md). The 2B worker selected previously measured branches. The 8B paths and answers reconstruct [the online runs](../codex-131-rua-living-hybrid/README.md). Each request got a final question after 280 ticks. No new questions, physics or stopping decisions. The 32 transfer conditions are four layouts of **one** graph × two objects × keep/change destination × ordinary/blocked release. Responses are paired by assigned request, **not** necessarily by identical terminal stimuli. The question and images matched on only 10/32 pairs. These are not ratings of architecture, model size or general RUA ability.

## Three different questions

| Transfer | Physical strict / 32 | Autonomous `DONE` / 32 | Strict AND `DONE` / 32 | False / `DONE` | `FAILED` / strict |
|---|---:|---:|---:|---:|---:|
| 2B | 12 | 32 | 12 | 20/32 | 0/12 |
| 8B | 15 | 5 | 4 | 1/5 | 11/15 |

The goal is the user's **last request**, not the tool's chosen placement. A declaration cannot change the physical verdict. The distinction between an agent declaration and an independent check follows the [ASPIRE documentation](https://scalelab-evolve.github.io/docs/zh/docs/roborsibench/policy-library/aspire/) and [declaration API](https://scalelab-evolve.github.io/docs/zh/docs/roborsibench/api-submit/). This is **not** a RoboRSIBench run or score. We did not add stabilization ticks, simulate an early stop, or infer the cost of making another call.

### Where did the difference come from?

| Physical result on the same request | Count | Both confirmed | 2B alone confirmed | 8B alone confirmed | Neither confirmed |
|---|---:|---:|---:|---:|---:|
| Both succeeded | 8 | 3 | 5 | 0 | 0 |
| 2B alone | 4 | 0 | 4 | 0 | 0 |
| 8B alone | 7 | 0 | 0 | 1 | 6 |
| Neither | 13 | 0 | 0 | 0 | 13 |

Of seven 8B-only placements, **six disappear** under the extra condition. On eight joint successes, **five become 2B-only confirmations**. The physical difference (8B minus 2B) is +3. The confirmed difference is −8: −3 from retained unilateral successes and −5 from split joint successes. There is no evidence here that asking for `DONE` changed what the robot did.

- **Normal release:** physical 12→10, confirmed 12→3, false claims 4→1. **Blocked release:** physical 0→5, confirmed 0→1, false claims 16→0. A `DONE` is not evidence of recovery. All strict and low-impact tolerant bits happened to agree on these records; the criteria differ.
- Leaving out each transfer layout in turn, the physical count difference ranges from 0 to +3, confirmed from −7 to −5. One omission removes the physical lead. These four dependent deletions are not confidence intervals. [Development](examples/dev-card.json) is separate: physical 3→6/8, confirmed 3→1/8.
- **Fixed-path controls, not trials.** Always saying `DONE` preserves *every* physical positive under the conjunction and falsely claims *every* failure. For the 8B paths this would move confirmed successes 4→15 and false claims 1→17. Always saying `FAILED` gets neither true nor false `DONE` credit. This arithmetic assumes answers cannot affect the executed path.
- **No recommended cost or composite score.** To see how a choice of costs can reverse a preference, give one unit to each true `DONE` and subtract λ for each false `DONE`, λ ≥ 0. On transfer the difference is −8 + 19λ. Equal credit occurs at **8/19**: below it 2B leads, above it 8B leads. The leave-one-layout-out crossings range from 1/3 to 1/2. Normal release alone crosses at 3; for blocked release 8B leads at every nonnegative cost. No cost is fitted. When any autonomous answer is unresolved we suppress this calculation.

## Reproduce or compare your controllers

From the checkout, using Python 3.10+ standard library only:

```sh
D=experiments/shared/codex-343-rua-claim-gate
G=scripts/vla_diag_rua_claim_gate.py
python -B -I -S "$G" "$D/examples/transfer-plan.json" \
  --pin 1fb8303c21985ecdb2693f34b791096f1cd4aed72036e34636e0c8f329302077 \
  --records "$D/examples/transfer-records.json" \
  --seal 60b71b065681deb0a1e371fbee737cace091714bddb4d5ca8e37dece175cb5d2
python -B -I -S "$D/audit343.py"
python -B -I -S -m unittest discover -s "$D"
# Source validation additionally needs NumPy and Pillow, not model weights:
python -B -I "$D/recount343.py"
```

The scorer runs as one file. The [example plan](examples/transfer-plan.json) and [measurements](examples/transfer-records.json) are evaluator files, **not** policy inputs. The historical projections are retrospective. For new participants:

1. Freeze the plan **before** evaluation. Use a common tick horizon, ordered arms (unique name and configuration digest, including permission), and unique requests. `start` identifies the common physical reset, `goal` the final requested goal, `condition` the assigned contrast. Include all changing factors in these identities. Use `reports=true` only when the same declaration opportunity is scheduled for every arm. Save `python -B -I -S "$G" my-plan.json` separately. `pin(x)` is SHA-256 of `encode(x)` in the scorer, not of pretty-printed bytes.
2. After independent physical replay, record each request in order, then each arm in plan order. `physical.ticket = ticket(plan_pin, request, arm)`; bind the replay digest, goal, actual ticks, `strict`, and `tolerant` booleans. Only complete panels work here. Never filter a truncated case; use [scheduled accounting](../codex-256-rua-scheduled-outcomes/README.md) instead. The scorer checks consistency, not sensor or replay authenticity.
3. `report.path = pin(physical)`. Store the digest of the specified final prompt and observations as `question`. `agent` gets a parsed `DONE` or `FAILED`. `adapter` is a fallback, never autonomous. For `late`, `invalid` or `missing` keep `answer=null`; do not invent an answer. Those positions earn no affirmative credit but are **not** explicit negative answers. Only the trusted host can validate arrival time and provenance. With `reports=false`, use `report=null` throughout: the [physical two-worker example](examples/pipes-card.json) has 8 real rollouts and **no declaration measure**. An absent reporting channel is not 0% error.
4. Commit the full `pin(records)` outside the submission, then run the same command with both pins. `by_request` follows `order`; `01` means only the second arm passed. `physical_to_verified` counts physical pairs by row and gated pairs by column. An empty conditional denominator yields `fraction=null`. A changed order, missing ticket or source, extra field or moved report rejects the comparison. Check role authority, shared frames and budgets at collection time, not by trusting digests supplied by the worker.
