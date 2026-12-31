# Was the object still in contact when the command changed?

[Study log](../2026-12-31-codex-348-atlas-repeat-paths.md) · [Contact rules](contact.md) · [Per-arm and paired evidence](rua-contact.json) · [Host-side reader](../../../scripts/vla_diag_rua_contact_timing.py) · [Open Control](../../../docs/vla_diag_rua_open_control.md)

## Result

This is an evaluator-side retrospective read of **72 already verified trajectories in 18 complete quartets**: 338 (4 requests), 339 clean (4), 339 with one held proprioceptive sample (4), 339 with two held samples (4), and 341 (2). It adds no policy calls, simulator runs, model ranking or new score. The result card is `41724210ee77b67a3dcdd30fd6b7725df18a3e2eea574fe95c198bbe1926e6d5`.

### The first changed command was not before the initial grasp

- In every command-changing pair from 338, 339, and both sensor-hold panels, the last common sample before the first changed command already had **three consecutive bilateral target-finger samples**. The shared prefix had zero bystander-contact ticks in every one of these pairs.
- The 341 pair was different: the only comparable command split was at zero-based action 150, with no current contact in the last 50 sampled steps, although the earlier tape had a prior stable grasp. The fixed arm later touched the basket for 21 ticks (steps 210–240); both compared arms failed. This does not establish that the later contact caused failure or that the takeover could have rescued it.
- The split locations were 150 for 338/339, 160 for the one-sample hold, and 170 for the two-sample hold. A split is the first **actual command** difference, not merely a writer change.

### Paired outcomes, strict success

| Cohort | B → D: gain / loss / both pass / both fail | C → D: gain / loss / both pass / both fail |
|---|---:|---:|
| 338 | 0 / 1 / 1 / 2 | 0 / 0 / 1 / 3 |
| 339 clean | 1 / 0 / 2 / 1 | 0 / 0 / 3 / 1 |
| 339 hold-1 | 1 / 0 / 2 / 1 | 0 / 0 / 3 / 1 |
| 339 hold-2 | 1 / 0 / 2 / 1 | 1 / 0 / 1 / 2 |
| 341 | 0 / 0 / 0 / 2 | 0 / 0 / 0 / 2 |

These are matched per-request transitions, not an estimate of a causal takeover effect. In particular, the three B→D gains in the 339 panels all occur after the target was already stably grasped in the common prefix; they are retention/transport cases, not evidence that earlier handback solved target acquisition.

### Bystander contact and writer identity

Whole-episode robot contact is counted as a union over bystanders, while consecutive finger contact is a separate event. The only non-zero bystander exposures in this archive were: 338 one direct arm for 12 ticks; 339 clean one fixed arm for 9 ticks; each hold panel one fixed arm for 9 ticks; and 341 one fixed arm for 21 ticks. The recorded writer at the first, third and last contacts is included in `rua-contact.json`, but writer identity is not treated as collision responsibility. No command-changing pair had exhausted the two-tick bystander budget before the split.

### Reproduction and refusal rules

At every pair the reader verifies the original registration, all four permission arms, packet/proposal/delegation prefixes, full 280-step action and state commitments, per-step contact streams, endpoint predicates, and the independent replay seal. An unchanged action tape has no split even if the writer field changes. A same-prefix event disagreement, missing arm, mixed request, missing return, changed physical verdict or re-signed tamper is rejected rather than scored.

## Event definitions

1. Keep the host’s complete four-arm registration: A direct, B fixed skill, C hybrid (committed for 20 ticks), D hybrid with optional reclaim at the midpoint. At every ten-tick decision **both** workers propose commands. A skill grant returning on schedule does not mean that a different action was applied.
2. Rebuild the original strict last-ten check, receiver-only relaxation and [low-impact condition](contact.md) from the verified episode. Contact masks `0, 4, 5, 6, 7` indicate no contact, robot-only, either finger, or both. For each step, count a robot touch of one or several bystanders **once**. The third such step exhausts the two-tick allowance. This is not the same as **three consecutive** finger-contact steps. A whole-episode pose maximum does not identify when a movement occurred.
3. Check all six pairs, including the packets, proposals and delegation decisions observed under identical applied histories. At a changed command of zero-based index `t`, the shared prefix includes measurements **1 through t**, not t+1. At index zero no measurement is available. An unchanged action tape has `split=null` regardless of writer changes. Identical commands with inconsistent physical evidence invalidate the quartet.
4. `before.mode` describes the last available target sample. `bilateral_three` requires the last **three** samples to have both fingers. `other_finger` includes shorter bilateral runs. `gap_since_robot` counts immediately preceding no-contact steps; null means never observed, zero means current contact. `first_suffix_bilateral_three` requires a full three samples **within** that suffix, not proof of another grasp. `by_writer` describes who wrote each sampled step, not who caused a touch or a loss.

These comparisons are within a fixed request and condition. [338](../codex-338-rua-crossed-handback/README.md) used text and hand feedback; [339](../codex-339-rua-visual-handover/README.md) used a fitted first-frame visual route with [two sensor holds](../codex-339-rua-visual-handover/hold.md) on the same starts; [341](../codex-341-rua-physical-pipes/README.md) used two fitting inputs and isolated worker processes. No refused trials or running evaluations enter. These are controller diagnostics, not a foundation-model ranking, new policy rollouts or an authorization to score a participant.

## Reproduce or attach a quartet

Run at the repository root with Python 3.10+ and NumPy. The independent numerical recount is standard library only.

```sh
D=experiments/shared/codex-348-atlas-repeat-paths
python -B -I "$D/rua348.py" --example example-348c
python -B -I -S "$D/audit_rua348.py"
python -B -I "$D/test_rua348.py"
```

`--example` requires a new directory. It exports a previously verified request and prints the two pins. For a new entry, **the evaluator** retains the plan digest before execution and binds the separately replay-verified quartet digest after collecting it. Use the command below with those independently held pins, omitting `--check` for a new report and using `--out` with a new filename.

```sh
python -B -I -S scripts/vla_diag_rua_contact_timing.py example-348c/plan.json example-348c/trials.json \
  --plan-pin "$PLAN" --receipts-pin "$TRIALS" --check example-348c/expected.json
```

`plan.json` binds the registered `scene`, integer `layout`, single-object `goal`, compiled `request` and `bddl` digest, handover `start` commitment and Open Control `registration`. The ordered list `trials.json` contains `start`, `wire`, `events`, `online` and `replay` per arm. Supply a full 280-step high-table Atlas contact trace and goal and closing bits, not a terminal summary. The closing stream here encodes binary gripper phases. `online` must contain the verified state and action traces, end-effector commitment and the physical fields in the example. Only use complete host evidence after the original protocol checks, including single-read delivery or sensor transformation where applicable. The bridge checks consistency, not actor identity, raw poses or simulator authenticity. Never expose the evaluator’s ledgers to the workers.
