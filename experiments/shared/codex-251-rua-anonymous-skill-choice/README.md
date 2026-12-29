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

## Swapping the skill labels changes the conclusion

[Full result](card.json) · [Frozen choices](selection.json) · [Independent recount](independent251.py)

On these 248 requests **the controller identity behind a letter mattered**. With correctly matched feedback, the Qwen3-VL-8B-Instruct text selector routed 223 requests to MolmoAct2 when it was B, but only 90 when it was A. It changed the physical choice on 149 requests. Neither encoding beat always routing to MolmoAct2 (64 strict successes). This is a counterbalanced, retrospective one-step dispatch test. It does not isolate a defect in the model architecture, and it says nothing about handling a new observation during a skill.

| Source examples | Strict /248 when A=TBD | Strict /248 when A=Molmo | Same physical skill /248 | Correct in both /62 | Wrong in both /62 | Only A=TBD / only A=Molmo correct /62 |
|---|---:|---:|---:|---:|---:|---:|
| Requested name withheld | 60 | 42 | 156 | 35 | 5 | 20 / 2 |
| Correctly matched | 62 | 39 | 99 | 33 | 4 | 24 / 1 |
| Misbound | 60 | 27 | 102 | 20 | 5 | 35 / 2 |

Both skills passed on 5 requests, neither on 181. Only **62** discriminate selection. Of these, 59 favor MolmoAct2 and 3 TBD-VLA; a two-skill oracle would pass 67/248. Never read the 57/62 matched hits in the first encoding alone as evidence of intelligent routing. The second encoding hits 34/62. The [source-copy rules](../codex-250-rua-target-transfer/README.md) pass 55, 56 and 56 respectively, independent of the letters. Correcting misbound examples gained 7 and lost 5 strict successes with A=TBD, gained 20 and lost 8 with A=Molmo. Relative to withholding the name the same gains/losses were 7/5 and 11/14. Thus correct feedback beat **wrong** feedback here but did not reliably beat **withholding** it.

- With identical encodings and any exact ties removed, the two-binding hits are 33/58, 32/60 and 16/57, respectively. The matched condition still flips 143/238 physical choices. There are 14 tied packets across 1,366 distinct calls. Do not treat the two encodings as independent trials.
- Matched examples cover 16/30 versus 14/30 instruction meanings. First-pass successes are 11 versus 7, tolerant successes 61 versus 39 and tolerant successes with regrasp 21 versus 11. The [tolerance check](../../../scripts/vla_diag_atlas_metrics.py) permits retries but also checks effects on bystanders; it is **not** a superset of endpoint strict success. A 20-tick follow-up was observable in 61 versus 39 cases; 59 versus 38 passed that check.
- The text worker spent 1,317.139 s in local calls inside 1,317.428 s of serial host wait. This excludes loading and synthetic checks. The physical clocks in the card are historical clocks **of the selected trajectories** (3,472 simulated seconds per binding per role), not a timed re-run of the combined policy.

To verify the released case without weights, GPU, simulator, network or third-party Python packages, from the repository root:

```sh
D=experiments/shared/codex-251-rua-anonymous-skill-choice
python -B -I -S "$D/independent251.py"
```

This independently regenerates the prompts, verifies the synthetic gate and both raw sessions, recovers decisions from the two logits, and recomputes the entire card from the prior paired ledger. Expected canonical SHA-256: `12ef2db14a1efec46988a2d8b6b8a72137be9545706f40c32cf4980ad6190708`. The ledger is already public; a checksum does not establish prospective blinding.
