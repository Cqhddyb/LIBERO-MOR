# Which controller would you hire for a new table?

[Registration](../2026-12-29-codex-251-rua-anonymous-skill-choice.md) · [Source-only labels](source.json) · [Schedule](schedule.json) · [Two-skill parent](../codex-250-rua-target-transfer/README.md)

This is a text-only selection question for an upper-level model. It is not a new physical trajectory, an autonomous Hybrid episode, or an assessment of visual grounding. The 248 forward requests each have two real executions. To pick **one**, the worker receives a destination-level summary from eight other target names in the source workspace, two source examples, and one request. No target poses, images, model names, workspace IDs, test feedback or role labels are sent.

For each request we test the requested name withheld, correctly matched examples, and the partner's results incorrectly attached to the requested name. Repeat every choice after changing **which physical controller A and B denote**, recoding the complete source feedback too. Always emitting the same letter now selects opposite controllers. This tests the binding, not a change to presentation order alone. The candidate words are single tokens. Compare their next-token logits; exact ties go to A and are reported separately.

## Recreate only the visible inputs

Use Python 3.10+ and a fresh output directory. No weights, model calls or simulator needed. The portable command uses the **input-only** plan and 496 source bits; it does not open a test ledger. Keep both the schedule and the source file on the evaluator side. Only send the JSON line with one `text` field to a stateless worker.

```sh
D=experiments/shared/codex-251-rua-anonymous-skill-choice
P=experiments/shared/codex-250-rua-target-transfer
python -B scripts/vla_diag_rua_skill_choice.py "$P/plan.json" \
  --pin 7ffe8f43d116769fa320e70808da8740a6caa631ac6d5400e048607192b5891f \
  --source "$D/source.json" --schedule 88be347994a38926099430a8f16d3c8eb7a5d9c3ab0ba5883e5ccca95b5ebdaf --out new-questions
python -B -I -S "$D/exam251.py"    # evaluator: verify source labels against the original commitments
python -B -I -S "$D/test_skill251.py"
```

The 1,488 logical positions collapse to **1,366** distinct packets. The first query of each route gives ten unique pilot payloads, leaving 1,356 others. The two encodings are byte-identical on six queries per role. A deterministic response must pick different physical controllers on those pairs: do not present this as sensitivity to visible information. On 52/248 requests the matched and misbound examples also look identical in both encodings. Such cases remain in the denominator but cannot distinguish these two conditions. A missing answer is not a failed physical task.

## Test a different upper policy

Use a fresh stateless call per **distinct** payload. Record two finite next-token scores in A/B order, not the winning skill name. Only the host may know which skill each symbol denotes. Keep the physical ledger and mapping outside the worker. The locally verified example uses the [isolated CPU worker](infer251.py) and [host](host251.py); changes to the prompt or teacher examples define another experiment. Do not resubmit a partially completed or uncertain call.

The [two-stage scorer](../../../scripts/vla_diag_rua_skill_card.py) expects a JSON object like this, with the placeholder row replaced by every unique call. `worker` must be a separately registered SHA-256 covering your own policy and decoding contract. `question` is the hash of the exact canonical payload **without** its trailing newline. The host's wait includes the local call; report serial totals for unique calls, not throughput under concurrency.

```json
{
  "schema": "rua-two-controller-logits-v1",
  "schedule": "88be347994a38926099430a8f16d3c8eb7a5d9c3ab0ba5883e5ccca95b5ebdaf",
  "worker": "<your worker pin>",
  "calls": [{"question":"<payload pin>","logits":[1.5,1.25],"local_ns":9000,"wait_ns":10000}]
}
```

With `$P` and `$D` set above, use one common command for two steps. The output redirection below assumes a UTF-8 shell. Use a **new** file for your decisions. Commit its canonical JSON SHA-256 separately as `LOCKED` before any physical join. Canonical encoding uses sorted compact ASCII JSON without a trailing newline, e.g. `json.dumps(obj,sort_keys=True,separators=(',',':'),allow_nan=False).encode('ascii')`.

```sh
skill_card() {
  python -B scripts/vla_diag_rua_skill_card.py "$P/plan.json" \
    --pin 7ffe8f43d116769fa320e70808da8740a6caa631ac6d5400e048607192b5891f \
    --source "$D/source.json" --schedule 88be347994a38926099430a8f16d3c8eb7a5d9c3ab0ba5883e5ccca95b5ebdaf \
    --worker "$WORKER" --answers "$ANSWERS" "$@"
}
skill_card > my-new-selection.json
# Only after independent commitment:
skill_card --selection my-new-selection.json --locked "$LOCKED" \
  --physical "$P/outcomes.json.gz" --receipt 2560ab927c70994bc97cf3b519bae98f5235c50807732867725fa93184b3a1d2
```

- `A_is_left` means A routes to TBD-VLA; `A_is_right` means A routes to MolmoAct2. Never choose a binding based on its score. Both use the same 248 exam requests. A constant letter means a flipped **physical** choice.
- `paired.all` measures physical consistency across both encodings. `one` restricts correctness to cases where just one measured skill passed. `both_right`, `both_wrong`, `left_binding_only` and `right_binding_only` partition those opportunities. `distinct_without_ties` excludes byte-identical encodings and exact score ties on either presentation. It is a sensitivity check, not a replacement denominator. With no opportunity the robust rate is null.
- `vs_withheld` compares the model's actions in the same binding. `vs_copy_rule` compares against the matching role of the deterministic [source-only baseline](../codex-250-rua-target-transfer/README.md). `matched_vs_misbound` goes from incorrectly associated to correctly associated feedback. Read the gains and losses, not only their difference. Selection does not generate any new skill trajectories.
- A receipt with a different question, a missing alternative, a duplicate or an impossible wait interval is rejected. The portable scorer checks a submitted record, **not** the truth of its self-reported timing or isolation. The original host is responsible for those checks.
