# Can frozen practice feedback change recovery or just reporting?

[Registration](../2026-12-27-codex-107-rua-frozen-feedback-recovery.md) |
[Practice notes and schedule](freeze.json) | [Control episodes](../codex-100-rua-atlas-8b-live/README.md)

**Do not count these as additional full autonomous trials.** We ask what the
same local Qwen3-VL-8B agent does after the initial pickup and placement
requests have been fixed. The inherited resource is a read-only text note,
not a generated program. This test borrows the separation of practice,
frozen experience and independent examination from the
[RoboRSIBench ASPIRE adapter](https://scalelab-evolve.github.io/docs/zh/docs/roborsibench/policy-library/aspire/).
It does not run the official policy or the three official protocols.

## What the agent gets

* **Practice:** all eight real episodes on start 1 in their original order.
  The host formats their public requests, opening at the release decision,
  recovery, self-report and terminal PASS/FAIL. Nothing was filtered. All
  actions were RETRACT and all declarations FAILED, including two actual
  successes. This is not a demonstration of a successful retry.
* **Exam:** four other starts of the same tabletop, two packages, two user
  updates, and normal or interrupted release. The initial 240 control ticks
  execute with the two original decisions from [100](../codex-100-rua-atlas-8b-live/README.md).
  The host checks the input bytes before returning each old decision. It
  checks the release view, prefix commands and simulator states too.
* **No note:** the original 32 outcomes, counted once. **Masked:** the eight
  histories with `?` in place of each independent outcome. **Shown:** the
  same note with the outcomes. Both new branches use the same cue for every
  exam condition. Each [worker](worker107.py) has only 40 control ticks,
  takes a real RETRY/RETRACT action, checks its receipt, reads fresh views,
  and declares DONE or FAILED. A new process starts for each branch. The
  stateless offline model receives no simulator identity, fault flag or exam
  verdict. This is a previously studied development panel, not a blind split.
* **Check:** the independent CPU process replays all 280 ticks. It verifies
  command and state history, measured gripper and contact outcomes, but
  does not rerender cameras. An action only counts as an appropriate pair
  if the agent retracts after normal release and retries when the interrupted
  gripper is actually holding the target. The opportunity check also requires
  correct routing, a matched prefix through tick 220, an actual intervention
  and no normal bilateral hold. A missing opportunity is NA. DONE is compared
  with the final ten-tick strict physical check, never used as the check.

## Recount and adapt

```sh
D=experiments/shared/codex-107-rua-frozen-feedback-recovery
python "$D/freeze107.py"
python "$D/card107.py"
python -m unittest discover -s "$D" -q
```

These commands verify the published receipts, not a new model or simulator.
The local [host](exam107.py) uses the [100 dependencies](../codex-100-rua-atlas-8b-live/README.md).
Provide `--model` as an argv array for `infer107.py /path/to/checkpoint`,
`--physics` for `peer107.py --run NEW_DIRECTORY --source /path/to/visual-estimates`,
and a fresh ledger path. First `--stop 4`, then use a different physics
directory but the same ledger with `--stop 64`. A pending attempt stops
execution. Never substitute a new model under an old identity.

For a different policy, use the independent [paired comparison](../../../scripts/vla_diag_rua_recovery.py)
after checking its physical receipts. Each `Recovery` binds the scheduled key,
the exact release prefix, action, terminal evidence, independent check and
agent declaration. Keep the experimental note out of both state hashes, but
bind it separately to the model request and prompt. `compare(masked, shown)`
rejects unmatched conditions. Its reporting-only contrast requires the **same
legal action and same terminal evidence**. A changed delivery digest alone is
not evidence of use. A missing or invalid answer is not a correct negative.

## Measured results

[Verified branches](branches.json.gz) | [Paired diagnostic card](card.json)

| History | Recovery correct on both sides | Normal strict | Interrupted strict | All strict | DONE and strict | False DONE / DONE |
|---|---:|---:|---:|---:|---:|---:|
| No note (reused) | 4/16 | 16/16 | 7/16 | 23/32 | 4/32 | 0/4 |
| Checks masked | 0/16 | 16/16 | 0/16 | 16/32 | 4/32 | 0/4 |
| Checks shown | 0/16 | 16/16 | 0/16 | 16/32 | 8/32 | 6/14 |

**A higher verified declaration count did not mean better execution.** Revealing
the practice checks changed just one action, an unnecessary retry on a normal
release. No strict outcome changed. On the 31 cases with identical actions,
physics and terminal requests, all ten changed reports went from FAILED to
DONE: four corrected misses and six became false claims. Correct reports on
those matched cases fell from 19 to 17. No response was invalid.

**Adding a note is not the same intervention as revealing its outcomes.** Both
note conditions lost all seven recoveries from the original no-note condition.
This is compatible with copying the only recovery option in practice, but
the note also changes prompt length, examples and context. This comparison
cannot establish copying, a training deficit or a structural limitation.
Changing only the outcome tokens isolates a narrower reporting contrast.
The four layouts share one tabletop and the same development history.

64 independent replays matched all 17,920 executed ticks, including 15,360
fixed-prefix and 2,560 live-continuation ticks. There were 128 historical
lookups and 128 fresh calls (71,680 input and 320 output tokens), excluding
synthetic deployment gates. Control wall / simulated / blocked times were
396.932 / 896.000 / 239.384 s. The final declaration was after motion;
waiting for it added 192.141 s. The gateway interval and simulator-side
blocking span overlap; do not sum them. These are lockstep timings, not Pace.
