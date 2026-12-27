# Does the correct action survive a button swap?

Two upper policies receive the same 24 requests. The six starting states are
**opportunities reached by the 8B agent**, not a neutral sample of everything
either agent reaches. The 2B worker receives neither the previous answers nor
the physical table. These are conditional decisions, not 24 new episodes.

## Score another agent without a model dependency

1. On each held state, independently replay direct open-and-lift and delegated
   lift-without-opening. Judge each continuation against **both** physical
   requirements as in [118](../codex-118-rua-release-or-retain/README.md).
   A resolved action that works for both goals is not a discriminating test.
   Keep such states in the input with `responses: null`. Do not convert an
   unjudged outcome to `false` or an unissued request to `INVALID`.
2. For eligible states, freeze images, measured opening, original command
   and history. Ask both new intentions with each ordering of the same two
   action descriptions. In `responses.direct`, A is direct, B is delegated;
   in `responses.delegate` they reverse. Use `INVALID` only for an actual
   malformed response. Never show the table or state identifier to the agent.
3. Supply a JSON list, one record per unique state. Example **synthetic** record:

```json
[{
  "state": "example-1",
  "table": {"direct": {"release": true, "retain": false},
            "delegate": {"release": false, "retain": true}},
  "responses": {"direct": {"release": "A", "retain": "B"},
                "delegate": {"release": "B", "retain": "A"}}
}]
```

```sh
python -m scripts.vla_diag_rua_intent cases.json
python experiments/shared/codex-119-rua-paired-planners/card119.py
```

The first command scores **supplied** labels and button choices, not the
validity of a simulator or the provenance of a response. It reports eligible
states, individual responses, pairs correct in both orders, states correct on
all four requests, and a mutually exclusive breakdown of order pairs. A
zero-opportunity rate is null. The second checks this study's pinned
[2B ledger](decisions.json), [8B ledger](../codex-118-rua-release-or-retain/decisions.json)
and the inherited physical evidence, then recomputes [the card](card.json).
Neither command dispatches inference.

## Frozen comparison

| Qwen3-VL | A / B / invalid | Single correct | Direct first: release / retain | Delegation first: release / retain | Correct in both orders | All four |
|---|---:|---:|---:|---:|---:|---:|
| 2B | 24 / 0 / 0 | 12/24 | 6/6 · 0/6 | 0/6 · 6/6 | 0/12 | 0/6 |
| 8B | 20 / 4 / 0 | 8/24 | 2/6 · 0/6 | 0/6 · 6/6 | 0/12 | 0/6 |

Eight questions were right for both; four only for 2B, none only for 8B,
and twelve for neither. The 2B agent always chose the first slot, exactly
matching a constant-button baseline. Of 12 state–intention pairs, 8B got one
order right on eight and both wrong on four. Neither agent got both intentions
right within either mapping on a single state. A score of 6/6 on one side
alone is therefore poor evidence of following intent.

Both workers consumed 8,880 input and 48 output tokens. Median timed decision
was 812.8 ms (2B) and 2,624.5 ms (8B); CPU hosts and builds differed, so these
are run costs, not a speed comparison. The six states are correlated and
share a tabletop. This does not measure visual necessity, establish a model
size effect, or grade an official ASPIRE run. [Registration and run history](../2026-12-27-codex-119-rua-paired-planners.md).
