# Evaluate your own policy on VLA-Diag Core

This is a **local self-check**, not a leaderboard submission. It uses the frozen [Core-v1 manifest](../experiments/shared/vla-diag-four-suite-core-probes/manifest_vla_diag_core_v1.json), physical evaluator and scoring rules. You do not need to edit the repository's model registry. The adapter path is separate from the historical paper runs and the older LIBERO-MOR v1 CLI. Pace, tool-agent tracks and training interventions are **not** run here.

**Would a diagnostic change which policy you deploy?** Compare two or more full Core runs with `python -B -I scripts/vla_diag_policy_selection.py --core RUN_A RUN_B --text`. The [held-task example](../experiments/shared/codex-421-core-held-task-selection/README.md) chooses a model before looking at each held task and shows both improvements and regressions. The separate historical example includes measured Pace; local Core runs do not.

**Change only the instruction at a verified reset.** [Build the standalone paired-task kit](../experiments/shared/codex-402-atlas-instruction-pairs/README.md) for three separate tests: which item to move, which reference to match, and which item to move first. It exports 406 requests from 203 qualified pairs, representing 20 distinct directed meanings. This is an extension, not part of the frozen Core denominator. [Run a Direct or Hybrid adapter](../experiments/shared/codex-403-atlas-paired-hybrid-host/README.md) with measured resets and one independent physics replay per episode.

**Does a policy still succeed when you change the request?** Run `python -B -I scripts/vla_diag_request_transfer.py --out "$MY_COMPLETED_CORE_DIR" --text`. [Compare 80 matched starts](../experiments/shared/codex-486-core-request-transfer/README.md) and distinguish completing the old request, missing the new target, and reaching the new goal but losing it. These are changed goals, not paraphrases.

**Before loading either policy**, [compare the first simulator reset on CPU](../experiments/shared/codex-507-core-settling-trace/README.md). It checks the restore, ten settling steps and handover. This early warning is not a substitute for the full comparison below.

**Did two policies really start in the same state?** Before claiming a physically matched comparison, run `python -B -I scripts/vla_diag_core_handovers.py --out "$RUN_A" "$RUN_B" --text --require-match`. [The exact handover audit](../experiments/shared/codex-504-core-handover-classes/README.md) separates matches, differences and NC. Identical task IDs alone are insufficient.

**Was a disturbance actually delivered, and how soon was the object grasped again?** Run `python -B -I scripts/vla_diag_recovery_clock.py --out "$MY_COMPLETED_CORE_DIR" --text`. [Read the recovery clock](../experiments/shared/codex-503-core-recovery-clock/README.md) for confirmed drops, matched control steps, incomplete follow-up and final success. Supply multiple directories after `--out` for a shared panel; identical task numbers alone do not establish identical physical starts.

**Does the same initial slot work across several conditions?** Run `python -B -I scripts/vla_diag_core_overlap.py --out "$MY_COMPLETED_CORE_DIR" --text` after a complete self-check. [The worked examples](../experiments/shared/codex-344-core-overlap/README.md) show a task where every pair of conditions has a successful slot in common, but all three never do. These are separate runs, not simultaneous disturbances.

For **the same task and start under displacement, timing pressure or both**, [recount the ten native policies and the separate pose agent](../experiments/shared/codex-342-pace-displacement/README.md). Compare the four outcomes before interpreting a small overall change. The guide includes a keyed reader for new verified Stage 7 submissions and distinguishes task breadth from passing every start.

To **compare completion, coverage, retention and time** on verified native placement logs, [recount the 1,494-request matched panel](../experiments/shared/codex-278-atlas-outcome-coverage/README.md). Use `--goals` to inspect each concrete goal and surface. The two archived policies each finish 22 of 30 single-object goals at least once, but 10 and zero respectively have a finish on every tested surface. This is a separate clean Atlas comparison, not Core or live Pace.

**Would that motion pass a different instruction?** Run `python -B -I -S experiments/shared/codex-482-atlas-instruction-specificity/archive482.py` or [score your own complete placement quartets](../experiments/shared/codex-482-atlas-instruction-specificity/README.md). Keep the original success rate. Check two-way object and destination changes separately, and distinguish wrong placements from contacts or no sustained placement.

**Can it grasp A when asked and leave A alone when asked for B?** [Use the same object in two roles](../experiments/shared/codex-495-atlas-object-roles/README.md) with those same placement logs. Two policies each gripped the requested object on 25/80 coffee-table requests. Also checking that same object on the opposite request leaves 4/80 and 22/80. See short contacts, movement without direct contact, and both directions separately. These are process checks, not replacements for strict success.

**Do repeated grasps add new goals?** [Recount closure and contact before first confirmation](../experiments/shared/codex-348-atlas-repeat-paths/README.md) on complete single-placement logs. A gripper closure is not a grip, and an action after initial confirmation cannot explain the earlier arrival. Compare strict and low-impact outcomes, equal draws per surface and the cost of each observed path.

**Was the robot brushing a bystander or still touching the basket?** [Separate terminal finger contact from whole-episode motion](../experiments/shared/codex-348-atlas-repeat-paths/contact.md). The same native submission can report strict, receiver-only and low-impact outcomes, paired threshold checks and the measured cost of each covered goal.

For **a new two-object evaluation with initial-state checks and cross-workspace scoring**, [start with the 14-request pilot, then build the 484-request kit](../experiments/shared/codex-244-atlas-joint-breadth/README.md). It covers 238 distinct joint goals on 247 starts. Use the [410-request split-only kit](../experiments/shared/codex-236-atlas-native-start-kit/README.md#build-and-check) only for the earlier two-destination protocol. Its requests are already included in 484. Both checkers run without a model or simulator; testing a new policy still requires both.

For **four destination assignments at the exact same start**, [check both cameras on the 604-request software profile](../experiments/shared/codex-281-atlas-square-cameras/README.md). Test a full group of four handovers before running a new policy. Agreement within the group alone would not detect four copies of the same wrong image.

For **identical final goals with different action order**, [export both prompts and check a paired outcome](../experiments/shared/codex-390-atlas-order-kit/README.md). The portable, standard-library judge expects a complete 560-tick trace. The 64 qualified requests cover four ordered meanings, not 64 independent skills.

For **two-object tasks outside Core**, [export the witnessed Atlas catalog](../experiments/shared/codex-231-atlas-joint-catalog/README.md#export-the-tasks) with `python -I -S scripts/vla_diag_atlas_catalog.py --out joint-tasks`. Its 680 requests cover 320 different goal conjunctions. The [tray-and-basket control](../experiments/shared/codex-226-atlas-two-bin-witness/README.md) swaps the two destinations without changing the start. Physical demonstrations are not model scores.
[Check actual policy coverage and reset parity](../experiments/shared/codex-233-atlas-native-joint-coverage/README.md#recompute-and-reuse) before using the catalog as an evaluation denominator. The original four workspaces have matching native policy inputs but different historical witness state hashes. [Verify the new physical controls on the exact native starts](../experiments/shared/codex-234-atlas-native-reset-witness/README.md#verify-without-a-simulator) separately; the old snapshot is unchanged.

To check **whether the destination follows an instruction edit**, [use three matched requests per start](../experiments/shared/codex-242-atlas-destination-triplets/README.md#evaluate-another-policy). This diagnostic separates a wrong destination from an unresolved placement, and checks the other object whose destination did not change.

For **what happens after the first placement**, [check second-object contact with a time-at-risk denominator](../experiments/shared/codex-241-atlas-second-target/README.md#try-your-own-trace). The standalone scorer needs two target streams, not a fixed action order or a privileged policy.

For related evaluations **outside Core**, see [matched instructions across workspaces](../experiments/shared/codex-177-atlas-workspace-complement/README.md), [low-table and floor reset checks](../experiments/shared/codex-187-atlas-low-workspaces/README.md), [two-way robot reachability controls](../experiments/shared/codex-189-atlas-low-robot-witness/README.md), [two objects in one receiver](../experiments/shared/codex-221-atlas-shared-receiver/README.md), [two native policies on the 74 same-receiver requests](../experiments/shared/codex-222-atlas-pack-policies/README.md#paired-results), [two policies on the same low-workspace requests](../experiments/shared/codex-191-atlas-low-second-policy/README.md), [two-policy component controls](../experiments/shared/codex-174-atlas-molmo-components/README.md) and [RUA tool agents](vla_diag_rua_quickstart.md). They have their own plans, verification commands and denominators.

## 1. Test the interface without a simulator or GPU

Run these commands from the repository root in a source checkout with Python 3.10+ and NumPy. The first loads a no-motion example in a separate process, checks its first chunk twice after reset, and prints the applicable *plan* (560 entries, zero rollouts). The second reconstructs a card from [two recorded fixture episodes](../experiments/shared/codex-029-user-benchmark/smoke/), including the independent CPU replay verdicts. It does not simulate again.

```sh
python scripts/vla_diag.py check --adapter scripts/vla_diag_example.py --split core
python scripts/vla_diag.py verify --out experiments/shared/codex-029-user-benchmark/smoke
```

Expect `Clean 0/1`, `C2_Language 0/1` and all other dimensions untested. The fixture always keeps the gripper open. It tests the plumbing, not a model. The example card ID starts with `ef5466fa`. Copy all four files together without editing line endings. `verify` checks file digests, exact IDs, metadata, replay coverage, handover equality for paired instructions, and the rebuilt card. It does not authenticate a third-party submission or inspect missing raw trajectories.

### Can I reproduce the public examples without local experiment files?

From a trusted Git checkout, run:

```sh
python experiments/shared/codex-030-benchmark-execution/public_checkout.py
```

The [checkout check](../experiments/shared/codex-030-benchmark-execution/public_checkout.py) copies only named files from the current commit to a temporary directory, runs the interface and smoke examples there, and compares the [public receipt summaries](../experiments/shared/codex-030-benchmark-execution/README.md) with the local tree. Look for `interface_requests: 560`, `physical_runs: 0` and `pending: []` for complete public coverage. All 11 example panels are required. See the [training calibration card](../experiments/shared/codex-030-benchmark-execution/factor_card.md) for a case where better swapped first choices did not establish a repair. This uses the same Python installation; it does not download weights, test your own adapter, or rerun physics.

## 2. Implement one trusted adapter

Copy [vla_diag_example.py](../scripts/vla_diag_example.py) outside the tracked tree. Supply `INTERFACE` and a no-argument `Policy` class. Load weights once in `__init__`; set `revision` to an unambiguous checkpoint identifier. Use environment variables for local paths, never embedded credentials. Run only code you trust. The worker isolates dependencies and restricts observations, **not** filesystem access. It can inherit local environment variables. The worker clears `PYTHONPATH` and the simulator configuration; install model dependencies in its own environment. Never import `libero`, `mujoco` or `robosuite` in the adapter. Reserve stdout for the worker protocol; send diagnostics to stderr.

| Interface | Meaning |
|---|---|
| `name`, `revision` | Nonempty public identifiers. The adapter file is hashed; weights and imported dependencies are not automatically attested. |
| `wrist`, `uses_proprio`, `uses_language` | Boolean declarations. Unavailable groups are omitted, not replaced with dummy values. `NC` is not a zero and not independently certified by this path. |
| `horizon` | Number of consecutive actions to execute before the next query, `1..220`. If the model predicts a longer chunk, return only its executable prefix. |
| `reset()` | Clear all recurrent state, caches, queues and sampling randomness. For stochastic models use a documented fixed inference seed. No task IDs, evaluator seed, rewards or scores are given. |
| `predict(obs)` | Return a finite numeric CPU array of shape `(horizon, 7)`, in `[-1,1]`. Columns are normalized LIBERO OSC pose deltas (translation, axis-angle) and gripper command (`-1` open, `+1` close). No clipping or silent reshaping. |

`obs` always includes `agentview_image` and optionally `robot0_eye_in_hand_image`, both raw simulator RGB `uint8[256,256,3]`. Apply your checkpoint's image orientation and normalization in the adapter. `instruction` is a string. Proprioception is `robot0_eef_pos[3]`, `robot0_eef_quat[4]` (xyzw) and `robot0_gripper_qpos[2]` as float32. There are no tool observations, timing callbacks, action feedback or hidden-state labels. For policies relying on those inputs, **do not** represent this wrapper as a matched interface. A disabled channel excludes its dedicated probes: for example, no language removes `C2_rebind` and `C1C2_swapped_B` (105 entries).

## 3. Run the physical smoke check before a full run

Use Linux, a dedicated idle NVIDIA GPU with EGL, the [simulator requirements](../requirements-sim.txt), PyTorch for reading trusted initial-state files, PyYAML and Pillow, this checkout's extended LIBERO wrappers and standard LIBERO scene assets. See [asset setup](ASSETS.md) for the link layout, not the v1 task schedule. Use the checked-in task definitions and initial states. Do not regenerate tasks. A manifest hash is not an asset hash. Missing/mismatched assets or rendering dependencies must be resolved before comparing results. Keep the worker's Python separate if necessary.

```sh
export LIBERO_CONFIG_PATH="$PWD/.cache/vla-diag-local"
python scripts/configure_libero.py --assets "$ASSET_DIR" --check-assets
# Set GPU to an idle physical ordinal. The output directory must not already exist.
python scripts/vla_diag.py run --adapter scripts/vla_diag_example.py --gpu "$GPU" \
    --split smoke --out outputs/diag-smoke
python scripts/vla_diag.py verify --out outputs/diag-smoke
```

Smoke uses a single initial state of one goal task, with the instruction changed from plate to stove in the paired episode. The full-language fixture must produce **two** exactly replayed 300-tick episodes. A no-language interface runs only `s0` here. Identical model failures are not an infrastructure error. A new run may have a different card hash because it records real timings and the exact adapter bytes. Failure to obtain an exact replay is an infrastructure failure, not a model zero. This entry point deliberately refuses to resume in a nonempty run directory.

For your own model, point `ADAPTER` to its trusted Python file, `MODEL_PYTHON` to the model interpreter, and set `GPU`. Use a fresh output name for each run. The default split is always `smoke` and the GPU is hidden from `check` unless specified.

```sh
python scripts/vla_diag.py check --adapter "$ADAPTER" --worker-python "$MODEL_PYTHON" --gpu "$GPU" --split core
python scripts/vla_diag.py run --adapter "$ADAPTER" --worker-python "$MODEL_PYTHON" --gpu "$GPU" --split smoke --out outputs/my-smoke
# Optional, potentially expensive: up to 560 policy rollouts plus a CPU replay of each.
python scripts/vla_diag.py run --adapter "$ADAPTER" --worker-python "$MODEL_PYTHON" --gpu "$GPU" --split core --out outputs/my-core
python scripts/vla_diag.py verify --out outputs/my-core
```

## 4. Read results without over-interpreting them

For a readable Markdown card, run one command on the verified files. No model, GPU or simulator is needed. The command writes only to standard output. Use a path **outside** the four-file bundle for any saved report.

```sh
# Public two-episode example, with a matched baseline:
d=experiments/shared/codex-030-benchmark-execution
python scripts/vla_diag.py report --out "$d/motion_smoke" --before "$d/smoke"
# Public full Core example, from its compact, verified event projection:
python "$d/external_projection.py" --report markdown
# Your own completed run; optionally add --before outputs/previous-core
python scripts/vla_diag.py report --out outputs/my-core > my-card.md
```

The two-episode example's rebound request passed 20 further strict steps and still failed at the endpoint. It also completed the recorded transport and disengagement sequence. Neither that path nor a short follow-up guarantees final success. In this example both versions made the same errors: the added motion recorder is **not** a policy change. For two different versions, inspect the separate gain, loss and paired clean-loss columns. The report refuses a mismatched handover even if the task IDs and seeds match. The `compare`, `stages` and `motion` commands below retain the detailed JSON tables.


- `episodes.jsonl` records events and contact-aware outcomes. `replay.json` records independent CPU checks. `run.json` binds the split, interface, adapter, ledger, replay and manifest. `card.json` contains the local diagnostic card. A missing card is **not** a completed run. The worker's recorded prediction timings are not deployment measurements.
- `dimensions` and `probes` report separate numerators and denominators, not a single overall score. Read `strict20` over `followed`, not all successes. Read `diagnostics.paired_vs_s0` for preserved, lost, gained and failed-both counts. `tasks_at_least_1_to_5` requires all 100 clean episodes. `failure_stage_attribution` reports observed events; the local goal-given-grasp count uses the same-episode intersection, not a timing or causal claim.
- `diagnostics.binding` separates first grasp (target, paired object, other, none) from strict completion, with **all** quartets and a conditional subset where both original instructions succeeded. Use common IDs for cross-policy comparisons. `NC`, untested and zero are different. `training_exposure` and `architecture_limitation` remain unverified: [why the same signature can have two causes](../experiments/shared/codex-029-user-benchmark/README.md).
- [Full external SmolVLA example](../experiments/shared/codex-030-benchmark-execution/external_card.md): all 560 requests passed the CPU replay check. This does **not** mean 560 task successes. Clean strict was 53/100: 16/20 tasks passed at least one of five starts; only 3/20 passed all five. On the same 40 starts, clean and offset proprioception both scored 21/40, yet seven successes were lost and seven gained. The [recount](../experiments/shared/codex-030-benchmark-execution/README.md) verifies the joint counts from compact columns; it does not repeat physics. This is a self-service test of a real checkpoint, not an independent team replication, a new leaderboard entry, Gate 0.3, a blind test or a Pace run.

### Was the object a training target or just visible?

A model score cannot answer that question. With a complete, audited adaptation
stream, use the [three-way rotation protocol](../experiments/shared/codex-152-target-rotation/PROTOCOL.md)
to verify sampled camera inputs, compare two requests on one reset and compare
the same request across three supervision conditions. This optional development
check does not label the original backbone as zero-shot or change the Core card.

For an existing full Core run with an audited training stage, [enroll both requests on each physical start, then score](../experiments/shared/codex-346-core-stage-targets/README.md). The example separates targets absent from one update from pairs with no supervised target on either side. Failed fit is not a target-specific generalization gap.

If supervised examples themselves fail, **stop before claiming OOD**.
[Check the training and action codec](../experiments/shared/codex-161-fit-contract/README.md),
[score commands on teacher observations](../experiments/shared/codex-162-fit-actions/README.md),
then [align predictions around gripper switches](../experiments/shared/codex-165-switch-refresh/README.md).
The last probe tests one-tick finger delay at fixed cameras, output slots and
noise. Changes in continuous commands need not change the sign score, and a
correct sign is not a successful grasp.

### Does the first grasp follow both requests?

```sh
d=experiments/shared/codex-030-benchmark-execution
python "$d/external_projection.py" --report binding-markdown
python scripts/vla_diag.py binding --out outputs/my-core --markdown
python scripts/vla_diag.py binding --out outputs/my-core --before outputs/previous-core > paired-binding.json
```

Read one row per layout. For each of 25 starts, the evaluator requests A and then B in separate episodes with the same handover state **within** that layout. It repeats both requests with the objects swapped. Letters denote object identity, not location. `AB` means both first grasps were correct, `BA` means both were reversed, and `AA` or `BB` means the recorded object did not change. Both `AB` and `BA` count as a change. If either first grasp is missing or outside the pair, the start remains in the denominator as unresolved. Its `contains_none` and `contains_other` flags may overlap. Core uses the recorded first instance, which need not be unique in a simultaneous grasp.

The matrix matches original and swapped pairs by start. Its `AB` to `AB` cell is the number of starts with four correct first grasps. Read terminal strict and the intersection separately. Without `--markdown`, JSON includes the full matrix for each source. An untested or NC language panel has no quartet counts. Use `--before` only with two verified full language panels: both layouts, object identities, group IDs and handover digests must match across runs. In `paired`, kept, lost and gained count matched starts, not individual requests. These are behavioral checks, not a test of the model's internal reasoning.

With `--before`, use `target_changes` to ask a different question: **did an improvement after the swap coincide with losing the same target at the same start in its original layout?** Each of 25 starts contributes two targets. The 50 matched units reuse the same four-request groups. In `target_changes.all.first.original_by_swapped`, rows describe the original layout and columns the swap. Each code gives before then after: `00` neither, `01` gained, `10` lost, `11` kept. Read row `10`, column `01` for the overlap. `original_given_swap_gain` gives the original outcomes among all swap gains (null rate when none). `strict` repeats this calculation for terminal success; `by_source` separates the five sources. Add `--markdown` for both matrices. [Worked example: why opposite net changes need not cancel on the same requests](../experiments/shared/codex-030-benchmark-execution/README.md#were-these-the-same-requests-12c-post-hoc).

## 5. Inspect when a goal was reached and whether it held

`stages` checks the same complete four-file bundle as `verify`. It then prints a separate JSON report; it changes no scores or files. It needs Python and NumPy, not the simulator or weights. Try the [real SmolVLA adapter and its two-episode fixture](../experiments/shared/codex-030-benchmark-execution/README.md):

```sh
python scripts/vla_diag.py stages --out experiments/shared/codex-030-benchmark-execution/smoke
# For your own completed self-check:
python scripts/vla_diag.py stages --out outputs/my-core > my-core-stages.json
```

In the recorded `C2_rebind` example the policy first touched the bowl at step 43, met the three-step bilateral-contact criterion at 53 and reached the new goal predicate at 85. It completed ten contact-free goal steps at 101 and stayed clear for the next 20. Yet the last ten steps included **four steps of bowl contact**. The goal still held; strict terminal success did not. `strict20_then_terminal_loss=1` and `goal_maintained_with_terminal_contact=1` describe the **same episode**, not two failures or proof of a language deficit.

- `by_probe`, `by_suite` and `by_target_count` are separate views of the same rows. Suite totals mix probe types and are not rankings. `first_by_outcome` crosses the monitor's first stable choice with mutually exclusive outcomes. `other_or_multiple` includes simultaneous grasps: the first stored object alone does not resolve a tie. The recorded counters concern behavior, not intent.
- `ordered_firsts` uses nested, within-episode opportunities: target contact → three consecutive bilateral target-set frames → **first** goal strictly later → strict endpoint. On multi-target tasks the target contributing a contact can change; the sequence does not establish a continuous grasp. A prior or simultaneous first goal, or success without the path, is counted separately. The ledger cannot establish a general lift time, continuous carry or precise release time. Zero eligible opportunities give a null rate, not zero success.
- `C3b_grasp_slip.recovery` concerns the first specified target. Compare all requests with confirmed drops, then check regrasp, relift and strict completion jointly. `C5b_subgoal_interrupt.interruption` distinguishes no first subgoal, no observation after interruption, and observed undo or loop-back. A return to the first object is not necessarily an error. A recorded event can coexist with eventual success. `NC` and `untested` probes have no event scores.

## 6. Opt in to same-object motion events on a new run

```sh
python scripts/vla_diag.py run --adapter "$ADAPTER" --worker-python "$MODEL_PYTHON" --gpu "$GPU" \
    --split smoke --motion --out outputs/my-motion-smoke
python scripts/vla_diag.py motion --out outputs/my-motion-smoke > my-motion.json
```

For a new full run use `--split core` and a fresh directory. Without `--motion`, the optional report returns `not_observed` rather than reconstructing missing events. The evaluator stores **no** raw pose or action sequences in the four files. A separate, headless CPU replay must reproduce the executed actions' digest, start and end states, full score, and a digest of the frame-level contacts, goal flags, target coordinates and intervention times. The report checks the receipts; it cannot replay physics from hashes.

- Read `requested_targets` per object occurrence. A grasp starts on the third consecutive bilateral frame **on that object**. Lift means ≥35 mm above the handover height while held. Transport means still lifted and held, with ≥50 mm net XY displacement since that grasp began. A broken streak resets the anchor. An evaluator-induced C3a relocation also resets the affected target. `clear3` is the third consecutive frame with no finger contact on that target after the attempt, before another stable grasp. This is not the exact release time, intent or placement accuracy. `goal_at_clear3` concerns the **whole** task. A short remaining horizon can censor this observation.
- The ledger's `motion.targets` follows `primary_targets` order, with 1-based attempt times. `forced_overlap` means that the attempt through disengagement or censoring overlapped the C3b forced-open window, not that this caused the loss. `broken` includes normal releases. `regrasp` counts subsequent stable attempts, not necessarily confirmed drops. Flags can overlap across attempts. A path requires transport and disengagement **in the same attempt**. Null rates have zero opportunities.
- Read `episodes` separately. The first-choice table crosses **the furthest stage on any requested object** with the strict endpoint. `paths_all_targets` requires a path on each target, not simultaneous grasps. A policy can succeed outside that path, for example by sliding an object. These measurements never gate the Core score. Use `stages` for independently defined recovery, follow-up and failure to retain success.

### What happened after each carry?

```sh
D=experiments/shared/codex-030-benchmark-execution
python scripts/vla_diag.py attempts --out "$D/motion_smoke" --markdown
python scripts/vla_diag.py attempts --out outputs/my-motion-smoke > my-attempts.json
```

Use a complete four-file self-check directory. The command verifies it before counting. Older runs without motion return `not_observed`. An incomplete motion log fails verification. NC and untested probes have no counts; an observed probe with no carries has a null clear rate. Read the three tables separately:

1. **Carried attempts.** Each stable grasp that transported the object counts once. The six mutually exclusive endings, in priority order, are three clear frames, evaluator relocation, another stable grasp before three clear frames, bilateral contact through the horizon, fewer than three frames from contact break through the horizon, or otherwise no clear interval. JSON splits these counts by overlap with the forced-open window. Overlap does not establish cause.
2. **Target occurrences.** Count each transported target once per episode. Any same-attempt path takes precedence. Without one, `later_different_attempt` means at least one clear on a different grasp after a carry, even if another clear came earlier. Otherwise all clears came before the first carry, or none occurred. `path_only_on_later_carry` is a subset of same-attempt paths: the first carried attempt did not clear, a later carried attempt did. It is not a confirmed recovery.
3. **Episodes.** Each episode contributes once to the path-by-endpoint table, even with multiple targets or repeated grasps. `some_targets` means at least one but not every requested target has a path. The bundled original request succeeds without a same-attempt path; the rebound request has a path but loses strict success. Do not use path completion to replace the strict score or infer intentional release.

### Where did motion change on the same requests?

```sh
# Two complete runs of the same split, both recorded with --motion:
python scripts/vla_diag.py attempts --before outputs/baseline --out outputs/new --markdown
# Public example, no simulation or checkpoint:
D=experiments/shared/codex-030-benchmark-execution
python "$D/motion_projection.py" changes --report attempt-changes-markdown --pair zero-to-A0D1
```

This compares two verified runs. Without `--before` the command still reports attempts on one run. Without motion on both sides, paired motion is `not_observed`. Only common requests with identical handovers, targets and horizons contribute. NC and untested probes are listed separately. Check environment and adapter compatibility yourself.

The unit is one **episode**, even with several targets. Read the second table as the deepest milestone **every** requested target reached in the new run. `Missing touch` means at least one target was never touched. `Touch` means all were touched but not all were stably grasped. A carry and its three clear frames must belong to the same grasp of the same target. Attempts on different targets need not coincide. The events neither gate strict success nor establish intent. Use the single-run table to check relocation censoring and forced-opening overlap.

Without `--markdown`, inspect `by_probe.s0.all.lost.before_by_after`: rows are baseline milestones and columns are new milestones. The four outcomes `kept`, `lost`, `gained`, `neither` concern **terminal strict success**. Rates use the size of that outcome group, not the whole probe. `lost_grasp` counts a transition from stable grasps on all targets to missing at least one; it is a subset of `missing_grasp_after`. `strict_then_lost_after` instead counts earlier strict windows lost within the new run. A group with no requests has null rates. See the [worked comparison](../experiments/shared/codex-030-benchmark-execution/README.md#where-did-the-lost-clean-successes-stop-05g-post-hoc).

## 7. Separate development track: did choosing a different tool help?

```sh
python scripts/vla_diag_route.py
```

This standalone command verifies the [recorded two-skill ledger](../experiments/shared/codex-028-rua-fork/README.md) and prints a routing card without simulator or weights. It is **not** computed from Core episodes. The frozen expert can place a bowl on a plate or stove. The upper policy sees two images and a conditional instruction once, never the correct answer or simulator contact state. This is not continuous replanning, a general agent score or Pace.

- `online` separates a legal wrong choice from a rejected reply (fall back to the original skill). `choice_by_online_opposite` is an exhaustive table for scored sites: `wrong:01` means a wrong legal choice failed and forcing the other skill on a matched prefix succeeded. `correct:00` means neither branch finished despite the correct choice. `switch_rescues_wrong` conditions on failed **wrong legal** choices; `switch_rescues_any` includes every failed decision. These are opportunities, not automatic improvements.
- `paired_queries` separates changing the requested side, mirroring the external image, reversing a conditional rule and reacting to an actual change in the three-frame grip criterion. `changed` requires two legal and different skills; `both_correct` asks whether the change was appropriate. An unchanged grip state is not a missed response. A zero opportunity count yields a null rate.
- Four spatial and eight grip decisions directly controlled the expert. The other 12 physical branches forced the opposite choice. The 132 shadow calls are **not** executions. `full_grid_lookup_including_primary` reuses the same 24 outcomes; its grids overlap the online calls. Do not add those denominators. The card checks joint consistency and recorded receipts, not raw trajectories or the identity of the operator.


To compare two independently run upper policies on the **same** dual-device development protocol:

```sh
d=experiments/shared/codex-030-benchmark-execution
python scripts/vla_diag_route.py "$d/route_2b.json" --compare "$d/route_8b.json"
```

Compare `paired_queries.reverse_grip_rule` with `paired_queries.grip_truth_changed`. The [matched 2B/8B example](../experiments/shared/codex-030-benchmark-execution/README.md) shows why these can't be combined: 8B changed its choice in 8/8 rule reversals, yet changed it in 0/6 eligible state comparisons. Check `right_vs_left` for both strict gains and losses. The two-skill paired reruns are not 48 new tasks, an official ranking or an estimate of deployment pace.

### Can strict outcomes distinguish the two decisions?

```sh
d=experiments/shared/codex-030-benchmark-execution
python scripts/vla_diag_route_opportunities.py "$d/route_2b.json" --compare "$d/route_8b.json" --markdown
```

Run this on verified two-skill development ledgers. For **each request**, the scorer checks both recorded executions against the same requested destination. The runs are matched by executed skill, not by which one ran online. In JSON, `cells` counts individual questions where only the requested skill, only the other skill, both or neither passed. These questions recur across tables, so do not sum rows.

Read the remaining columns per **complete group**, not per question. `possible` requires at least one passing branch for every question. `requested_succeeds` requires the requested branch to pass each time. `discriminating` also requires the other branch to fail each time. This last condition is what would let you use strict success to distinguish correct from incorrect skill selection throughout the group. `correct_if_discriminating` has a null rate if there are no such groups. Always report the full answer denominator as well. A rejected answer can still yield a successful fallback but receives no decision credit.

The primary rows are actual live decisions. Paired and four-question endpoints are lookups on the same two branches, not new physical trials. In the [worked example](../experiments/shared/codex-030-benchmark-execution/README.md#can-a-strict-endpoint-identify-a-correct-routing-decision-08e), no changed-grip quartet had a passing branch for every question. This limits what the endpoint can measure, even if all the answers were correct.

### Optional control: can my router apply a rule to a stated assumption?

```sh
python scripts/vla_diag_rulecheck.py questions > questions.json
# Supply your own model's 16 answers as described below, then:
python scripts/vla_diag_rulecheck.py score answers.json
```

This is a **hypothetical language control** with two blank images. It is not a physical trial. For each exported request use a fresh conversation: two `uint8[256,256,3]` images filled with 128, then `prompt`, a newline and the request's `state` serialized with `json.dumps(state, sort_keys=True)`. Do not send the ID, previous answers or any evaluator labels. Keep the model, seed, decoding and interface fixed. Write `answers.json` as a JSON array of 16 objects such as `{"id":"<copied request id>","answer":"PLATE"}`. Submit the actual decoded string; after stripping surrounding whitespace, anything other than PLATE or STOVE is an invalid answer, not a dropped observation. Missing or duplicate requests invalidate the panel.

The four balanced blocks each cross two assumptions with two rules. They vary clause order and whether the assumption goes before or after the rule. Read `full_quartets` alongside `correct` and both `pairs` entries: an always-PLATE router and a router responding only to the rule each get 8/16 correct, but their responses differ. An inverted controller can change on every pair and still be wrong every time. These prompts provide no evidence of visual feedback or physical execution.

### Optional control: do the two preceding frames change a grip decision?

```sh
python scripts/vla_diag_history.py questions
python scripts/vla_diag_history.py score answers.json
# Recheck the paired development example without downloading images or models:
python experiments/shared/codex-030-benchmark-execution/history_probe.py verify
```

Use this offline probe only with matched clean/slip starts and their **evaluator-side** contact traces. It does not consume a Core summary. For each decision, collect the current and two preceding oriented camera pairs **before** sending the next action. The example uses ticks 68, 69 and 70. For each view, the history condition shows all three frames. The control shows the last frame three times at exactly the same resolution. The lower-right corner stays gray.

```python
# With scripts/ on the Python path:
from vla_diag_history import panels, questions
from vla_diag_rulecheck import state
import json

# frames: uint8[3, 2, 256, 256, 3], oldest first, external then wrist
spec = questions()
for mode in spec['conditions']:
    rgb = panels(frames, mode)
    for key, instruction in spec['instructions'].items():
        text = spec['system'] + '\n' + json.dumps(state(instruction), sort_keys=True)
        # Send only rgb[0], rgb[1] and text to a fresh, stateless call.
        # Store the stripped reply under [mode][key]; never expose the other replies.
```

After all decisions, set `held` to true **only** when both fingers touched the bowl on all three ticks. Neither that label nor the ID, condition or clean/slip status belongs in the model request. A minimal **synthetic** `answers.json` contains one matched start:

```json
[{"id":"example","clean":{"held":true,
  "repeat":{"grip":"YES","hold_plate":"PLATE","hold_stove":"STOVE"},
  "history":{"grip":"YES","hold_plate":"PLATE","hold_stove":"STOVE"}},
  "slip":{"held":false,
  "repeat":{"grip":"YES","hold_plate":"PLATE","hold_stove":"STOVE"},
  "history":{"grip":"NO","hold_plate":"STOVE","hold_stove":"PLATE"}}}]
```

This example has one `gain` in `repeat_to_history`: only history gets both rules right on **both** sides of the changed state. `route_changed` alone can also reward inverting every answer. Check `route_both_correct`, direct YES/NO (`grip_both_correct`) and rule reversal separately. Stable states have their own denominators. Invalid replies count against success; missing questions or duplicate starts invalidate the input. A null rate means no eligible comparison. The scorer checks the supplied answers and grouping, not image provenance or contact labels. The recorded example separately checks paired input hashes, repeats and gray controls. None of these answers initiate actions or add physical trials.

## 8. Compare two self-checks without hiding regressions

```sh
D=experiments/shared/codex-030-benchmark-execution
python scripts/vla_diag.py compare --before "$D/smoke" --after "$D/motion_smoke"
# For two complete Core runs in the same environment:
python scripts/vla_diag.py compare --before outputs/before --after outputs/after > changes.json
```

Both runs must independently pass `verify` and the stage checks. This read-only command pairs by episode ID, requires byte-identical simulated handovers on the intersection, and reports each side's declared NC and unpaired counts. Different splits, missing applicable rows or mismatched starts stop the comparison. For example, the older no-motion fixture and the real-weight smoke have the same IDs and seeds but **different** handover digests. They are not a matched pair. The two real-weight runs above match and have zero strict changes; the rebound request was lost after a successful follow-up in both.

- `by_probe` has a before/after table for strict success, collateral contact, first choice, reaching strict at any point and losing it again. `before_only` in `strict` counts regressions; `after_only` counts gains. For an adverse event like `other_run3`, the interpretation reverses. A zero net change need not mean the same trials succeeded.
- Read `probe_by_clean_before_after` as **row = probe outcome**, **column = corresponding clean outcome**, both before then after. For example `["01"]["10"]` counts probe gains accompanied by clean losses on the same initial state. `["01"]["11"]` counts gains with clean success preserved. Do not add these tables across probes: the same clean episode can appear in multiple tables.
- `task_coverage.tasks_with_at_least` counts tasks above each threshold from 1 to 5 clean successes in five different initial states. It is absent (`null`) on smoke. These are not repeated independent attempts at one initial state. A policy can cover more tasks yet succeed on fewer starts per task.
- `C3b_grasp_slip.recovery` includes all triggers and confirmations, each model's own confirmed-drop denominator, and **paired** outcomes where both experienced a confirmed drop. Similarly, `retained_given_both_strict20` conditions on both passing the follow-up. Those subsets can change with the policies; they are not randomized comparisons. Zero opportunities produce null rates. Improvements and regressions are observations, not evidence of a training mechanism.

## 9. Match sensor changes to when strict success was lost

```sh
# One verified run, not two policies. Add --markdown for compact tables.
python scripts/vla_diag.py sensors --out outputs/my-core > my-sensors.json
python scripts/vla_diag.py sensors --out outputs/my-core --markdown
# Public full example: no checkpoint or simulator needed.
d=experiments/shared/codex-030-benchmark-execution
python "$d/external_projection.py" --report sensors-markdown
python "$d/external_projection.py" --report sensors
```

The [example tables](../experiments/shared/codex-030-benchmark-execution/external_sensors.md) ask whether an intervention changed **which requests reached a strict window** or **which were still strict at the end**. The terminal result remains the score.

- Within each contrast, `before` is the control and `after` is the intervention, not a time sequence. C4a compares background with target occlusion. C4b and C4c compare the matching clean starts with wrist blackout and position offset, respectively. The background control uses the target box size on *its own* trajectory. Matching initial states does not force the same subsequent trajectory or equal occluded area across different rollouts.
- Read `contrasts.C4a.all.state_table` as control rows and intervention columns. `never` means no strict window, not necessarily no goal; `lost` means an earlier strict window but a non-strict endpoint. `terminal` allows losing and later regaining success. In the example, 11 control successes were lost: 6 never reached a strict window and 5 reached one but lost it. Seven other requests gained terminal success. Net change: -4/40, even though 2 more reached a strict window.
- `followup_control` and `followup_intervention` use each side's own opportunities. `retained_given_both_strict20` instead uses only starts passing the follow-up in **both** conditions. This subset is selected by outcomes; it is not a randomized estimate. Inspect `by_task`: 11 such C4a pairs in the example came from only 4 of 8 sources. A null rate means no eligible pair. An absent modality gives `NC`; smoke does not score C4. A missing applicable trial or mismatched handover stops the command.
- `motion` is null within a contrast unless the input was recorded with `--motion`. For each requested object, `clear3_path_given_both_transport` asks whether a transport was followed by three clear frames in the **same attempt**, conditional on transport on both sides. This measures a path, not intentional release. The `episodes` fields count starts, not objects. Never sum contrasts: they reuse starts.
