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
