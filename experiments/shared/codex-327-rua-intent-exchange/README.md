# What if the opposite instruction triggered a retry?

[Registration](../2026-12-31-codex-327-rua-intent-exchange.md) · [Frozen rule](../codex-324-rua-text-baseline/README.md) · [Counter](../../../scripts/vla_diag_rua_intent_exchange.py) · [All count distributions](exchange.json) · [Source join](score327.py)

With exactly **154 retries** in either case, swapping which request triggers them changes strict finishes from **384/640 to 248/640**. This is an after-the-fact sensitivity analysis of a rule frozen before the target outcomes. It is not a second live policy or a new set of trials.

For each ordered object pair, exchange the first decisions under the two opposite user instructions. Keep the real first delivery, the requested destination of B, and each recipient's own measured paths. Do not move a trajectory to a different reset. Use one exchange bit for the two instructions **across all surfaces**. An instruction always gets the same response. Retry counts match within each reset and first delivery, not just overall; wall time is not matched.

| Endpoint | Original | Exchanged | Gained / lost by exchange | Mean over all allocations | Both starts, original → exchanged / 320 |
|---|---:|---:|---:|---:|---:|
| Strict | 384 | 248 | 9 / 145 | 316 | 69 → 1 |
| Low impact | 381 | 248 | 9 / 142 | 314.5 | 69 → 1 |
| Transport witnessed | 310 | 243 | 79 / 146 | 276.5 | 0 → 0 |

Only 21 of the 44 object pairs have different first decisions for their two requests. The other 23 pairs stay fixed. Of the 640 positions, 308 change first decisions. The 21 bits define **2,097,152** distinct allocations, not that many physical trials. For each of the three position counts, two allocations (including the original) tie at the original count, none exceeds it. Every allocation has zero transport-witnessed dual finishes. These are exact finite counts under a restricted comparison, **not p-values** or upper bounds for controllers that see the return. The two tied allocations need not be the same across endpoints.

| Surface | Strict: original → exchanged | With this surface omitted |
|---|---:|---:|
| Main | 108 → 69 / 176 | 276 → 179 / 464 |
| Kitchen | 108 → 69 / 176 | 276 → 179 / 464 |
| Living | 73 → 49 / 132 | 311 → 199 / 508 |
| Study | 95 → 61 / 156 | 289 → 187 / 484 |

The advantage is not explained by retry count alone. It does not establish that a model reads user intentions, that controls transfer to novel objects or that a visual input causes a gain. A fixed text rule can exploit regularities of these tasks and skills. Check [required switches](../codex-319-rua-tabletop-controls/README.md) separately.

```sh
D=experiments/shared/codex-327-rua-intent-exchange
python -B -I -S "$D/score327.py" verify
python -B -I -S -m unittest discover -s "$D"
```

The standard-library reader verifies the source controls and text commitments. It computes integer score frequencies twice: first by adding one object pair at a time, then by enumerating the two halves independently and combining them. An object pair with different decisions but tied effects still counts as two assignments. No variable pair means no exchange distribution (`null`).
