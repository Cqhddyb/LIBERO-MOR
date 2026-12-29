# VLA-Diag Atlas · full-process transfer extension

**Measured coverage:** [Recount the six-workspace inventory](../codex-262-atlas-placement-inventory/README.md) or [bring a policy](../codex-257-atlas-policy-entry/README.md). AT01 below is the original four-workspace candidate bank, not the measured denominator.

**RUA quick start:** [External practice and exam interface](RUA.md#bring-a-policy-practice-and-exam-on-a-fixed-decision-tree) · [Practice and feedback results](practice_card.md) · [Online recovery](rua_card.md).

[Experiment registry and status](../2026-12-25-codex-031-atlas.md) · [frozen Core quickstart](../../../docs/vla_diag_quickstart.md) · [prior ten-policy audit](../codex-024-b3/README.md)

## AT01 · Inspect the candidate task bank (Python 3.10+, standard library)

From the repository root, use fresh paths for the two exports:

```sh
python experiments/shared/codex-031-atlas/bank_audit.py
python scripts/vla_diag_atlas.py scenes
python scripts/vla_diag_atlas.py export --scene kitchen--butter--red_coffee_mug --init 1 --goal ar-bp --out example-request
python scripts/vla_diag_atlas.py manifest --out candidate.jsonl
```

`ar-bp` means **put the butter in the wooden tray and the red coffee mug on the plate**. These are simultaneous goal predicates, not a prescribed temporal order. `ap-br` reverses the destinations while keeping the requested objects. `ap`, `ar`, `bp`, `br` request just one object. `p` always denotes the plate; `r` denotes the basket or the wooden tray. The bystander mug is never a target. A policy must **not** receive `request.json`, source IDs, `slots_mm`, predicates, region geometry or any other privileged state.

The four first layouts form a target-slot × receiver-slot cross; the fifth varies positions. A scene graph is the joint work surface, pair of manipulable categories, two receivers and a bystander. It is **not** a new room mesh. The 4 arena types and 45 pairs yield 180 graphs. The same graph under six assignments gives 1,080 scene tasks. Collapsing across contexts leaves 30 single and 180 conjunctive semantic goals (210 total). The 900 reset specifications give 5,400 clean request specifications; multiple requests per start are dependent, not independent trials. The [digest](candidate.json) binds the exact JSONL stream, including generated BDDL hashes and seeds.

This is a **candidate** bank. `bank_audit.py` independently parses each generated specification and checks matched assignments, references and coverage. It does not prove that an item is reachable or that a model has never seen it. Fixed BDDL regions alone are not exact simulator snapshots. Do not reuse historical scores, mix with Core, or count planned perturbations as executed runs.

## AT02a · Does changing the instruction change the simulator reset?

`python experiments/shared/codex-031-atlas/verify_reset.py` checks the [paired CPU receipt](reset.json), including the exact roster and per-pair equality. It does not simulate. To run the physical gate, install the reference simulator stack and scene/object assets, and use `python experiments/shared/codex-031-atlas/native_reset.py --out NEW_PRIVATE_DIRECTORY` (CPU only). The handover is after 30 open-gripper, zero-motion ticks at 20 Hz. Inspection uses all frames from tick 20 through 30. The branch index order is `ap-br`, `ar-bp`. Object indices correspond to A, B, plate, second receiver, bystander. Predicate indices are `ap`, `ar`, `bp`, `br`.

The native parser accepted all 5,400 request specifications. AT02a physically checked **20 of 900 starts**: each pair of independent environments gave equal state traces and terminal hashes and all 40 branches met the initial-state checks. This is an initialization check, not an action, reachability or visibility test.

## AT04a · Instruction contrasts and underspecified requests

```sh
python scripts/vla_diag_atlas_language.py show --scene kitchen--butter--red_coffee_mug --init 1
python scripts/vla_diag_atlas_language.py show --scene kitchen--butter--red_coffee_mug --init 1 --key correct_target--ap
python scripts/vla_diag_atlas_language.py manifest --out language-candidates.jsonl
python experiments/shared/codex-031-atlas/language_audit.py
```

Each start has 24 additional determinate prompts and 8 set-valued prompts. Clean controls, alternate targets and alternate receivers point back to AT01. A correction is in the original utterance, **not** a mid-execution interruption. Exclusion disambiguates the requested goal; it is not an independent prohibition on all contact. Reversing conjunction order does not prescribe action order. Choices and destinations are mentioned in both orders for underspecified requests. These are matched variants, not additional independent tasks, physical rollouts or human-rated prompts.

`show --key` prints the policy-facing utterance only. Keep the manifest and `Request` on the evaluator side. Call `Request.score` with four observed terminal booleans (`ap, ar, bp, br`). This reports predicate compatibility, not contact-audited SR. For a genuinely set-valued request `determinate_goal_met` is null. A multi-goal hit is shown separately. Only after an explicit question on a preregistered interactive branch may the evaluator issue `confirmation(choice)` and pass the corresponding choice to `score(…, asked=True, clarified=choice)`. Never grade a single ambiguous utterance against one arbitrarily chosen intent. Report paired reply branches separately from unassisted episodes. `summary` distinguishes no eligible opportunities from zero correct. The [pinned metadata](language.json) does not certify image visibility, naturalness or model capability.

## AT06a · Add process quality and timings to a new transfer rollout

Use [the private observer](../../../scripts/vla_diag_atlas_metrics.py) on the evaluator side, for determinate goals only. Record a full fixed horizon, never stop at first success. Both camera acquisition and bookkeeping after handover cost wall time. This pseudocode is for a synchronous adapter; record the actual wait spans and the full outstanding request spans separately for asynchronous adapters.

```python
recorder = TransferRecorder(env, scene_id, goal, horizon)  # at handover, after warmup
for tick in range(horizon):
    if needs_chunk():
        actions = recorder.clock.synchronous(get_cpu_reply, allowed_observation)
    applied = actuator(next_command(actions))
    step_and_update_observation(applied)
    recorder.tick(applied[-1])  # executed gripper command, not requested one
result = recorder.finish()
```

`terminal.strict` is the legacy ten-tick readout, not an attempt count. The independent `quality.tolerant` requires terminal goal retention and fingers off the target, allowing repeated attempts or a brief brush only if collateral displacement and tilt stay within 10 mm and 10° and total collateral robot contact spans ≤2 sampled ticks. An early knock can fail that check even if terminal strict passes. `quality.first_pass` also requires terminal strict, one stable grip per target, as many closure segments as targets, and no collateral contact. Segment counts are behavioral proxies, not human labels. `quality` is null without complete motion and robot-contact channels. A contact between control samples may be missed. These thresholds are protocol conventions, not safety limits.

`clock.full` measures the entire post-handover horizon and `clock.first_strict` ends at the first completed strict window, or is null if none. `wall_minus_sim_s` is signed. It includes more than inference and is **not** the same as `blocked_s`. `request_sum_s` can exceed `request_union_s` for concurrent calls. P50/P95 use complete replies only. Use one monotonic timebase, not host clocks from different machines. No clock is inferred for legacy records.

## AT02b · All paired CPU starts, with failures

```sh
d=experiments/shared/codex-031-atlas
python "$d/reset_census.py" --verify "$d/census.json"
```

The [receipt](census.json) reuses the 20 checked AT02a pairs and binds the other 880 to the generator and target assignments. Both independent branches produced identical simulator state traces in **900/900 pairs**, but **13 pairs failed the initial-state gates**. They remain recorded with reasons under `summary.failures`, not counted as zero model scores. Of 180 scene graphs, 169 retained five eligible starts, nine retained four and two retained three at this gate. `eligible_reset_indices` records **only** this test. It does not certify that the intended objects stayed at their slots before tick 20, that the camera sees them, that either transfer is achievable or that the scene is suitable for OOD claims. No policy was run. The `--run` mode requires a fresh private output directory and is not needed for verification.

## AT02c · Can the endpoint distinguish the assigned receiver from its alternative?

`python experiments/shared/codex-031-atlas/placement_controls.py --verify experiments/shared/codex-031-atlas/controls.json` rebuilds the calibration counts. [The receipt](controls.json) encodes the final ten control ticks in `ap, ar, bp, br` order: bit 0 is the native predicate and bit 1 is direct MuJoCo contact between the target and the receiver body. `2` is contact only; `3` is both. The old region predicate alone is not a body-contact measurement.

The evaluator, **not a policy**, positioned two objects above their respective destinations and let them settle for 40 open-gripper ticks. 72/80 intended and 0/80 crossed assignments satisfied both tests throughout the terminal window; both intended objects passed in 32/40 controls. By destination: basket 20/20, wooden tray 18/20, plate 34/40. These are paired readouts on the same 40 controls, not 160 episodes. A failed drop does not prove the task impossible, and successful injection does not demonstrate robot reachability. The wall times here only exercise instrumentation, without inference.

## AT05a · Separate command, actual execution and effect

`python experiments/shared/codex-031-atlas/calibrate_faults.py --verify experiments/shared/codex-031-atlas/fault_calibration.json` reconstructs the [published calibration](fault_calibration.json) without stepping an environment. `--run NEW_PRIVATE_DIRECTORY` requires the reference CPU stack. Do not run a new calibration just to verify the old one. The primary roster consists of four starts times native, zero, J2 torque attenuation (ticks 11–16), and a one-tick lateral force on A (tick 11). The additional eight replays are checks, not independent trials. At fixed scripted commands, zero matched native on 4/4 starts, and 4/4 starts per active intervention cleared the effect thresholds (1 mrad or 10 mm relative to native). No model was tested here.

Apply [SensorFault](../../../scripts/vla_diag_atlas_faults.py) to clean observations on **every control tick**, including ticks without a new policy request. Distinguish an active window from a query that actually receives changed data. A policy not consuming the channel is NC. The image patch, stale wrist image, stale EEF y and stale gripper probes currently have synthetic tests only. Do not expose physics handles, contact labels, trigger metadata or uncorrupted alternatives to the policy.

## AT02d · Filter early displacement and poor camera exposure before running a policy

```sh
d=experiments/shared/codex-031-atlas
python "$d/sightlines.py" --verify "$d/sightlines.json"
```

Use `summary.screened_indices` from [the receipt](sightlines.json), not the count of syntactically valid requests. The original 900 matched traces were replayed once each. Of the 887 previously eligible starts, 29 more had layout problems and 30 others had insufficient geometric exposure. The intersection retains **828 starts**, covering all 180 graphs but only 132 complete five-start blocks. Use complete blocks for balanced paired analyses or explicitly report missing cells. A screen failure is not a model failure.

The layout test checks each of five bodies at all 31 sampled poses (maximum planar drift ≤25 mm and local up-axis change ≤20°), plus final slot distance ≤35 mm and a unique nearest slot. The external-camera check counts first visible geom hits over a 96×96 grid at the handover camera transform. A, B and both receivers each require ≥12 hits. The bystander contributes an occluder but has no minimum count. This is **not** an RGB recognition or reachability test. The original 13 AT02b failures are still ineligible. The optional `--run NEW_PRIVATE_DIRECTORY` performs a whole new physics audit and is unnecessary for checking the receipt.

## AT03a · Change the mechanism, not just the wording

```sh
d=experiments/shared/codex-031-atlas
python "$d/articulation_gate.py" --verify "$d/articulation.json"
python scripts/vla_diag_atlas_articulation.py export --out fixture-example --id atlas-articulation-v1--main--wooden_cabinet--flat_stove--butter--s0--top--off--close_top-then-on
```

The example requests **close the top drawer then turn on the stove**. Its reversal uses the same physical definition and terminal predicate list. Pass only the instruction and allowed observations to the policy. `score(start, actions, handover, path, horizon=...)` consumes evaluator-side joint positions (three drawer translations in metres, then knob radians). It separates final ten-tick retention, first three-tick subgoal completions, order errors, loss after retention, and movement of other controls. Uncommanded motion includes transient excursions. Order is not expressible in the terminal BDDL conjunction alone. This is not the transfer grip/contact score.

Across three surfaces, two cabinet styles and two bystanders, the candidate bank has 12 graphs, 240 scene endpoints, 384 order-sensitive programs, 480 reset specifications and 2,640 requests. Collapsing contexts gives 38 predicate sets or 20 operation sets if cabinet styles are also collapsed. [The pilot](articulation.json) parsed all requests and tested 12 physical starts; 10 passed. In two, nominally closed drawers drifted into a dead band. Do not invert `open` to infer `closed`, nor `on` to infer `off`. No policy ran in this pilot.

## AT03b · Fixture start coverage, not policy scores

`python experiments/shared/codex-031-atlas/fixture_census.py --verify experiments/shared/codex-031-atlas/fixture_census.json` checks the [468 additional measurements](fixture_census.json) plus the locked 12 pilot rows. The 290/480 passing starts retain 236/240 scene endpoints and 376/384 scene programs. Their shared physical definitions correspond to 708 single and 836 ordered requests, **not** independent physical trials. All 190 rejected starts violated the requested initial joint state by handover. Neither a stable final pose nor failure of the opposite predicate implies that a joint started in the required state. The `eligible_ids` list only certifies this reset gate.

The [matched single and ordered fixture gate](../codex-143-atlas-fixture-quartets/README.md)
checks four independent CPU and camera resets per selected start. Every
opening request failed initial target visibility despite passing joint checks.
Do not use this screened subset to estimate an opening versus closing gap.

## AT08c · Why the reset hash must travel with the result

`python experiments/shared/codex-031-atlas/host_parity.py --verify experiments/shared/codex-031-atlas/host_parity.json` rechecks the [cross-host receipt](host_parity.json). All 18 Linux reconstructions passed their local reset gate; **none** had a bit-identical trace or final state to Windows, even with matching package versions. This is not a measurement of the size of the discrepancy. Never silently substitute matching seeds for matching states or treat an environment mismatch as a policy failure.

## AT08e · A host-local development fixture, not a portable leaderboard

`python experiments/shared/codex-031-atlas/linux_camera.py --verify experiments/shared/codex-031-atlas/linux_camera.json` checks the [five-start receipt](linux_camera.json). CPU and EGL matched across opposite assignments on this host. Their 256² camera hashes and segmentation counts matched in the two rendered branches. Start 1 did **not** match the other Linux host. Replay or re-establish the gate on the deployment stack before pooling results. AT08d recorded a partial asset list: include the robosuite `models/assets/base.xml` fixture as specified in AT08e-r1. The legacy data, split and leaderboard are not inputs.

## AT06b · Breadth at equal strict SR

`python scripts/vla_diag_atlas_breadth.py --plan PLAN.json --pin CANONICAL_PLAN_SHA256 --results RESULTS.json` checks the pinned list of eligible **clean** single-goal requests and returns a JSON card. See [the executable example](test_breadth.py) for the envelope shape and falsification tests. Each `item` binds its own physical handover, scene, assignment and start. Provide an independently pinned plan, not a list extracted from successful outputs. The scorer checks replay digest consistency; it does not itself run the independent simulator. On incomplete inputs it returns missing IDs, no scores and exit code 2.

For a task with `r` strict passes among `n` distinct starts, coverage at `k` is `1 − choose(n−r,k)/choose(n,k)`. The denominator can change with `k`; use `coverage_complete_five` for a fixed task panel. This is an observed finite set, not five stochastic retries of the same physical initial state. Two synthetic policies both score 8/20. Results per task of `[5,3,0,0]` cover 2/4 tasks and solve 1/4 on every start; `[2,2,2,2]` cover 4/4 and solve 0/4 on every start. Neither dominates both axes.

## AT08f · First real Atlas policy, shared-start development only

```sh
d=experiments/shared/codex-031-atlas
python "$d/policy_smoke.py" --verify "$d/policy_smoke.json"
```

The [receipt](policy_smoke.json) checks a **single start** using SmolVLA-LIBERO. Four clean instructions, one zero control, two actuator/environment interventions, four sensory interventions, two determinate rewrites and two set-valued instructions produced 15 episodes, 420 requests and 15 matching CPU replays. No clean assignment succeeded (0/4), so this scene alone cannot measure a perturbation-induced loss in success. All four sensory interventions changed the delivered input and the action at tick 11. Five gripper closures on `ap` resulted in **no stable target grip**. Gripper activity is not evidence of successful retries.

Full-horizon totals were 65.391 s wall, 210.000 s simulated and 38.149 s blocked. These are measured synchronous evaluation intervals, not the GPU reservation time, a deployment-rate experiment, or an estimate made from RTF. The verifier recomputes the public summary; full simulated replay also requires the private commands, not distributed here. A new physical run requires a compatible host-local reset gate, a fresh directory, dedicated GPU, independent worker interpreter and the pinned model and tokenizer. See the [session](../../../scripts/vla_diag_atlas_session.py) for the interface boundary.

## AT08g · A clean panel without redispatch

```sh
d=experiments/shared/codex-031-atlas
python "$d/clean_panel.py" --verify "$d/clean_panel.json"
```

[The locked roster](clean_schedule.json) reuses exactly four clean AT08f cells. The [report](clean_panel.json) contains only 16 new episode receipts, plus the combined score. One of 20 runs touched and stably gripped the target (layout 4, `br`). Fifteen had extra closing segments but none reacquired a stable grip. Neither strict nor tolerant success occurred on any task. `strict20` is **undefined**, not zero. This one-scene floor does not identify a cause or establish an actionable skill set for a routing agent.

## AT09a · Exam interaction for a pose-tool agent

[Interface profile and adoption limits](RUA.md) · [host code](../../../scripts/vla_diag_atlas_rua.py) · [executable examples](test_rua.py). This is a local subset of the published RoboRSIBench interface. No official plugin or ASPIRE run is implied.

## AT09b–h · Frozen-tool RUA pilot

[Diagnostic card](rua_card.md) · [How to interpret and recount it](RUA.md#at09fgh-five-start-diagnostic-card-and-matched-release-controls). Run `python scripts/vla_diag_atlas_rua_card.py --check` from the repository root. A local Qwen3-VL-2B-Instruct worker made four decisions in each of 40 related physical trials, with exact-input memoization. Strict SR was 15/20 normally and 0/20 under interrupted release. At 15 matched, correctly routed failures, changing only the final tool salvaged all 15. This is a single-scene development test of decision quality under a fixed visual skill set. It is not a native ASPIRE run, a VLA ranking, or a measurement of generalization to unseen tasks.

## AT02e · Physical witnesses for two-object goals

```sh
d=experiments/shared/codex-031-atlas
python "$d/robot_witness.py" --verify "$d/witnesses.json"
```

This is an evaluator-only **privileged positive control**, not a benchmark agent. At the smallest screened layout in 20 of the 180 scene graphs, the same controller tried both opposed assignments. Each run executed 560 physical ticks without resetting between placements. Each package must independently be held bilaterally for ≥3 ticks, lifted ≥30 mm and transported ≥100 mm while grasped. The last ten samples must have both correct predicates and direct receiver contacts, neither wrong predicate, and no monitored finger contact. An independent process replayed the actual commands and checked the full state and event digests in all 40 cases. `--verify` recounts compact [receipts](witnesses.json); it does not regenerate the private trajectories.

Both objects were transported in 40/40 runs, but only 38/40 passed the terminal checks (main, kitchen, living: 10/10 each; study: 8/10). At least one assignment was witnessed in 20/20 graphs, both in 18/20. These 38 scene–task pairs represent 20 distinct predicate sets when arena is ignored. A failed control is not an impossibility certificate. Do not infer that all starts or all tasks in a witnessed scene are solvable.

## AT02f · Physical coverage of the dual-transfer bank

```sh
d=experiments/shared/codex-031-atlas
python "$d/dual_census.py" --verify "$d/dual_census.json"
```

[New rows and combined ledger](dual_census.json) · [40 reused pilot rows](witnesses.json) · [Registry and exclusions](../2026-12-25-codex-031-atlas.md). The verifier rebuilds the key set, checks disjointness and recounts both files. Run `--run NEW_PRIVATE_DIR --workers 4` instead to execute just the 320 nonpilot cases on the original physical stack. Never dispatch the pilot again as part of that command.

| Workspace | Matched dual assignments with a physical witness |
|---|---:|
| Main | 89/90 |
| Kitchen | 90/90 |
| Living | 89/90 |
| Study | 80/90 |
| Combined | 348/360 |

The split is 38/40 pilot and 310/320 additional. All 360 attempts achieved both carries and passed independent action replay. Twelve failed the final placement-plus-support check. Strict20 passed on 345/345 eligible follow-ups, not 360/360. All 180 scene graphs have a witness, 168 have witnesses for both assignments. Removing the workspace but retaining the receiver type leaves 180 distinct predicate sets with at least one witness. `summary.witnesses` enumerates the exact `(scene, layout, goal)` triples. This positive control uses privileged initial geometry and one screened layout per graph. It does not establish feasibility at every start, describe a learned policy, certify the single-object bank, or establish more distinct worlds than another benchmark.

## AT09i–j · What changes after a demonstration?

[Paired RUA diagnostic card](experience_card.md) · [Visual skill composition and paired demonstration results](RUA.md#at09i--can-the-visual-skills-be-composed) · [48 matched decisions](experience_exam.json). The three experience arms each achieved 8/16, but all eight preserved allocations and none of the eight swaps were correct per arm. The eight verified physical paths were reused. No ASPIRE, training-transfer or fresh-trajectory claim is made.

## AT08s · TBD-VLA on the separate AT08p tabletop layer

```sh
d=experiments/shared/codex-031-atlas
python "$d/tbd_gate.py" --native --verify "$d/tbd_native_gate.json"
python "$d/linux_camera.py" --verify "$d/native_camera.json"
python "$d/native_table.py" --verify "$d/native_table.json"
```

[Twenty requests and one independent zero check](native_schedule.json) · [Full compact receipts](native_table.json). Original 16-action architecture, execution horizon 12; the final chunk contributes four commands. The five starts pass their own CPU/EGL checks. **Do not combine with AT08e**: the ten pairs of images and pixel counts matched but none of the five physical state traces did. The synthetic gate and the zero check are not performance samples.

| Stage | Development outcomes |
|---|---:|
| Target touched / grasped | 10/20 / 10/20 |
| Strict window reached at least once | 6/20 |
| Strict20 on eligible follow-ups | 6/6 |
| Later lost strict by the fixed horizon | 3/6 |
| Terminal strict / tolerant / first-pass | 3/20 / 4/20 / 2/20 |
| At least one strict start / all starts strict | 3/4 tasks / 0/4 tasks |

Each of pudding→plate, pudding→basket and cream-cheese→plate succeeded at one of five starts; cream-cheese→basket at none. Each layout yielded target contact on only one package's two requests. This is a target-contact pattern, not evidence that a particular strategy or training deficit caused it. The 20 trials used 480 policy calls over 280 simulated seconds. Their measured episode clocks total 245.599 s wall time including 138.686 s waiting. This excludes startup, warmup, reset and independent replay; it does **not** imply meeting a real-time deadline.

The first reducer rejected the 40-character Hub revision after all 21 independent CPU replays had finished. The recount preserves the original row bytes and requires a separate, preregistered SHA-256 commitment to the full policy identity. It does not resubmit any requests. Public verification checks recorded evidence; it is not a rerun of the private action streams.

## AT07 · Which training exposure was actually checked?

[Snapshot-bound supervision audit](../codex-146-supervision-exposure/README.md)
checks sampled fine-tuning targets, layouts and starts separately. A held-out
start or a new arrangement of familiar targets is not an unseen-object test.
