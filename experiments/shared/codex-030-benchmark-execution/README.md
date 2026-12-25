# Real-weight user-path acceptance (not a leaderboard run)

This is an example external policy, not a new checkpoint or a second independent team. The policy imports only LeRobot, Torch, NumPy and the standard library. It receives no environment seed, task identifier, simulator state, scores or privileged events. Its own generator is reset to 60500 every episode. The simulator still uses each manifest seed. The resulting scores are **not** interchangeable with native runs using a different RNG protocol.

## Full external run (03): what does the card show?

[Read the generated card](external_card.md) · [Compact counts and receipts](external_core.json) · [Adapter](smolvla_external.py)

The external adapter completed all 560 requests with zero NC. Independent CPU replay on the evaluation node matched the handover, score and exact final state on all 560. Local checks rebuilt the same card and stage tables, including a second implementation of the joint counts. The two smoke requests do not add to these denominators.

- **Coverage and consistency differ.** Clean strict was 53/100. Of 20 tasks, 16 passed at least one of five starts, but only 3 passed all five. A start is a different initial condition, not another retry.
- **An unchanged score can hide different successes.** On the 40 starts with a proprioception offset, the clean and offset versions each passed 21. Only 14 passed both; 7 were gained and 7 lost. On the 80 rebind starts, 11 passed both, 4 were gained, 35 lost and 30 failed both.
- **First success is not retention.** On clean starts, 58 reached a strict window, 57 passed the 20-step follow-up and 5 of those 57 subsequently lost terminal strictness. Under external target occlusion, 7 of the 19 follow-up passes were lost, versus 1 of 18 with the matched background mask. The eligible subsets differ; these fractions are not a paired causal effect.
- **Selection and completion differ.** Of 50 swapped requests in 25 complete quartets, the first stable grasp was the requested object in 9 (4 strict), its partner in 25 (0 strict), and absent in 16 (0 strict). Only 1/25 quartets passed both original requests. Among 40 slip requests, 34 drops were confirmed, 22 were regrasped and lifted again, and 14 ended strict. This run did not record the motion supplement.

Rebuild locally without a checkpoint, simulator or GPU:

```sh
d=experiments/shared/codex-030-benchmark-execution
python "$d/external_projection.py" --report markdown
python "$d/core_recount.py" 03
```

### Does changing the first grasp mean both requests were followed? (12a, post hoc on 03)

```sh
python "$d/external_projection.py" --report binding-markdown
```

On the same 25 starts, the external policy chose the requested object first on 22/50 original and 9/50 swapped requests. It switched between A and B on **3/25 pairs in each layout**. All three original switches were correct (`AB`); all three swapped switches were reversed (`BA`). The two sets share just two starts, both `ABBA`. Every switch came from one of five sources, `object_04_cream_cheese` (3/5 starts per layout). The 16 original and 14 swapped unresolved pairs each include at least one missing grasp. No start had four correct first choices or four strict endpoints. This describes one adapter and the same 100 requests already counted in 03. It does not identify language understanding, training history or an architectural limit.

[Run on another policy](../../../docs/vla_diag_quickstart.md#does-the-first-grasp-follow-both-requests). Use the following to inspect matched changes or validation-only counts:

```sh
python "$d/motion_projection.py" repeat --report binding-markdown
python "$d/motion_projection.py" changes --report binding --pair zero-to-A0D0
# The other registered pairs are zero-to-A0D1 and A0D0-to-A0D1.
python "$d/factor_binding.py"
```

07c keeps 30 validation starts per condition separate from fitting controls and clean sentinels. It codes simultaneous first grasps as `other`, while Core uses the first recorded instance. The environments and task sets also differ. Do not pool these records or replace the registered primary contrast with the quartet summaries.

### Matched sensor transitions (11a, post hoc)

[Compact tables](external_sensors.md) · [How to read the JSON and run on a new policy](../../../docs/vla_diag_quickstart.md#9-match-sensor-changes-to-when-strict-success-was-lost)

For this one adapter, each comparison below uses the same 40 starts from eight sources. `Lost` counts earlier strict windows that were not strict at the end. Counts are control to intervention, not independent samples. `Both passed` restricts the terminal comparison to shared `strict20` passes; the last column gives how many sources contributed to that subset.

| Control to intervention | Ever strict | Lost | Terminal | Control only / intervention only at terminal | Terminal if both passed | Sources |
|---|---:|---:|---:|---:|---:|---:|
| Background to target occlusion | 19 to 21 | 1 to 7 | 18 to 14 | 11 / 7 | 10/11 to 6/11 | 4/8 |
| Clean to wrist blackout | 24 to 0 | 3 to 0 | 21 to 0 | 21 / 0 | No common passes | 0/8 |
| Clean to position offset | 24 to 23 | 3 to 2 | 21 to 21 | 7 / 7 | 14/17 to 16/17 | 6/8 |

An early-stop evaluation would reverse the direction of the C4a comparison: two more starts reached a strict window, but six more lost it by the endpoint. The common subset is not representative of all sources. This breakdown was designed after inspecting the aggregate results. It neither identifies a cause nor adds trials. The matching mask is sized using each rollout's own geometry, not identical frame-by-frame across divergent trajectories.

Use `python "$d/external_projection.py" --report sensors` for the per-source data or `--report sensors-markdown` for the displayed matrices. After the corresponding full motion projections pass their own checks, `python "$d/motion_projection.py" repeat --report sensors` and `python "$d/motion_projection.py" changes --report sensors` return the same schema keyed by run. Use the latter for **within-policy** sensor contrasts, not the existing **between-policy** `--report changes`.

**Independent arithmetic check for 03.** Run `python -I -S experiments/shared/codex-030-benchmark-execution/retention_projection.py --markdown` from the repository root. Omit `--markdown` for JSON by source. This standard-library check reads the published compact columns, handover commitments and frozen manifest directly. For C4b and C4c, 60 of 100 clean starts lie outside the 40 planned pairs; they are not missing observations. The joint follow-up row uses its own denominator, with no rate if neither side has a common pass. The acceptance check below compares all four paired event tables overall and for each source with `sensors`. This is a second count of the same observations, not another physical experiment.

**CPU acceptance check.** From the repository root with Python 3.10+ and NumPy, run:

```sh
d=experiments/shared/codex-030-benchmark-execution
python "$d/acceptance.py"
python "$d/acceptance.py" --json
```

All 11 registered example panels are published. Strict mode requires every panel (exit 2 if a panel is still unpublished). Missing or altered published evidence always fails, even with `--available`. `03` is the external full Core, `05d` its instrumented repeat, `07c` the 26-block development validation and `09b` the three fixed policy versions. The smoke example never substitutes for these. `stage8b` verifies a **partial**, quarantined physical battery, not the model called 8B in the routing tests. A successful public check does not fill that quarantine, grant a model pass or launch a new simulation.

**Check the committed files, not just the working tree.** From a trusted Git checkout:

```sh
python "$d/public_checkout.py"
```

This [check](public_checkout.py) reads a fixed list of Git blobs at `HEAD` and reconstructs the files in an empty temporary directory. It runs the [quickstart](../../../docs/vla_diag_quickstart.md) interface test and two-episode fixture there, then requires the public acceptance JSON to match the working tree after canonical serialization. It reports the commit, file-set digest, acceptance digest, verified panels and pending panels. The same strict exit rule applies. Commit changes to checked files first. No simulator tasks, private run directories or checkpoints are copied. CUDA and `PYTHONPATH` are cleared for the checks, but they share your installed interpreter and packages. This is not a sandbox, a fresh environment install, or the paper's anonymous package.

From the repository root, on an idle GPU with the [self-service environment](../../../docs/vla_diag_quickstart.md) and the complete local `lerobot/smolvla_libero` checkpoint, including its processors and cached tokenizer:

```bash
export SMOLVLA_LIBERO=/path/to/checkpoint
A=experiments/shared/codex-030-benchmark-execution/smolvla_external.py
# POLICY_PY is the interpreter with LeRobot 0.4.4, GPU is a free device index.
python scripts/vla_diag.py check --adapter "$A" --worker-python "$POLICY_PY" --gpu "$GPU" --split core
# Allow the previous process to finish releasing CUDA; do not bypass the idle gate.
python scripts/vla_diag.py run --adapter "$A" --worker-python "$POLICY_PY" --gpu "$GPU" --split smoke --out new-smoke
python scripts/vla_diag.py verify --out new-smoke
# Only after acceptance; use a fresh directory, not the smoke output.
python scripts/vla_diag.py run --adapter "$A" --worker-python "$POLICY_PY" --gpu "$GPU" --split core --out new-core
python scripts/vla_diag.py verify --out new-core
```

To rebuild the **two-episode** published fixture without the model or simulator:

```bash
python scripts/vla_diag.py verify --out experiments/shared/codex-030-benchmark-execution/smoke
```

The smoke fixture contains no images, raw actions or model weights. Verification rebuilds the two-episode card from a ledger and replay receipts; it is not another physics replay. The full example above uses a separate compact projection, not a public raw ledger. Neither example supports claims about a population, architecture, training exposure or real-time pace.

## Joint event pilot: measure progress without forcing a single path

This is a separate, post-hoc development check of the [007 basket event protocol](../codex-007/README.md), **not** a new Core score. Run from the repository root:

```bash
d=experiments/shared/codex-030-benchmark-execution
python "$d/event_audit.py"  # compare with joint_events.json
python -m unittest discover -s "$d"
```

[Source code](joint_events.py) · [Reconstruction](event_audit.py) · [Counts by source, handoff and model](joint_events.json)

For a new compatible trajectory, call `trace(runs, cell, horizon=280)` on 007-format `[length, bits]` events, then `summarize(rows)` separately per handoff. Missing traces are unobserved, not negative. For the [011 forced-drop protocol](../codex-011/README.md), use `horizon=365, drop_checkpoints=...`. Only 235 post-handoff steps count; the controller's grasp is **not** a regrasp. Prefix event hashes, pre-drop lift, ≥50 mm fall, outside-basket check and five final contact-free target frames must agree. The Core C3b perturbation is different and is not mapped to this protocol.

`first_by_phase` crosses first stable grasp identity with the furthest recorded target milestone at failure, or `strict`. Multiple simultaneous objects are `other`; no grasp is `none`. These are observations, not claims about intent or the cause of failure. Each chain transition has its own joint numerator and eligible denominator, with `null` for zero opportunities. Carry means *simultaneous* stable target grasp, ≥50 mm lift and ≤50 mm XY distance to the basket site. A new stable target grasp starts another attempt: a previous carry cannot be joined to a release after that regrasp. `clear_after_carry` requires a later in-basket frame with no monitored finger contact. `chain_strict` requires the final ten such frames to follow a carry from the same attempt. **Official strict success does not require this path.** Lost ten-frame streaks and final in-basket contacts are also counted independently.

Only sources 4–6 have intact diagnostic quartets without the prompt conflict. No new policy runs. Source counts are small; no independence, model ordering or architectural interpretation is assumed. Counts below are per episode; each row begins with the observed denominator.

| Source protocol / policy | n | Target touched | Held | Lifted | Carry | Clear after carry | Chain strict | Actual strict |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| E0 INTACT | 120 | 53 | 53 | 52 | 50 | 50 | 48 | 48 |
| E0 SmolVLA | 120 | 48 | 37 | 36 | 30 | 30 | 28 | 28 |
| E0 OpenVLA-OFT | 120 | 61 | 58 | 58 | 58 | 58 | 55 | 55 |
| Confirmed drop SmolVLA | 36 | 20 | 12 | 12 | 8 | 7 | 7 | 8 |
| Confirmed drop OpenVLA-OFT | 36 | 33 | 26 | 23 | 21 | 20 | 15 | 15 |

- On the same 120 E0 requests, SmolVLA and OFT both failed 64. Of those, 35 differ in first-grasp category and 19 in the target milestone at failure; **36 distinct requests** differ in at least one (not 35 + 19). On the same 36 drop requests the corresponding union is 12/16 shared failures.
- A useful counterexample is [SmolVLA source 6, init 1, swapped_B](../codex-011/diagnostic/smol-6-1-drop.json). After the 130-step prefix, the policy regrasped at 83, lifted at 88, entered contact-free at 186 and reached the first ten-frame streak at 195. It finished strictly without ever satisfying the carry proxy. A benchmark that makes every intermediate proxy a hard prerequisite would misclassify this success. Keep the endpoint, the path and exceptions separate.
- This pilot only supports same-task basket event codes. Existing Core ledgers do not retain every time-varying object pose and contact needed to reconstruct this sequence. Never fabricate those transitions from separate marginal counts or infer a missing training distribution from a behavior label.

## Core ordered-event report (offline)

```bash
python scripts/vla_diag.py stages --out experiments/shared/codex-030-benchmark-execution/smoke
```

[How to read the sidecar](../../../docs/vla_diag_quickstart.md#5-inspect-when-a-goal-was-reached-and-whether-it-held) · [Implementation](../../../scripts/vla_diag_stages.py) · [Tests](test_stages.py)

Unlike the basket-only RLE check above, this works with the standard v1 self-check ledger. It does not reconstruct unlogged events or alter the original card. In the real-weight rebind smoke episode the first goal occurs at step 85, the first ten-clear streak ends at 101, and `strict20` holds. The terminal window still contains four target contact steps. A zero strict outcome here is not evidence that the policy never reached the requested destination.

## Archived validation: did the policy ever succeed, and did it keep the result?

[Registration 05b](../2026-12-24-codex-030-benchmark-execution.md) · [Projection](core_firsts.json) · [Summary](core_firsts_summary.json) · [Reconstruction](archive_firsts.py)

```bash
python experiments/shared/codex-030-benchmark-execution/archive_firsts.py
```

This tests the same event logic on **5,255 previously evaluated Core episodes** (4,135 from eight policies and 1,120 from two extensions). It adds no rollouts and changes no score. These are counts over matched evaluation conditions, not independent trials or a new ranking. In particular, the policies' own failures and recovery opportunities are **different subsets**.

- Of 337 terminal failures across 1,000 clean requests, **157** had completed a strict ten-step streak. **113** of those also cleared the next 20 steps, yet failed by the end. **145** failures had the goal predicate throughout the terminal window but some finger contact. These sets overlap. They must not be added.
- On 720 applicable language rebind requests, the corresponding counts were **52 of 426** failures after a strict streak, **29** after a successful follow-up, and **27** with the final goal maintained but contact present. This set is not matched to all 1,000 clean requests. A failed rebind is not in itself a diagnosis of language non-use.
- On the same 100 clean cases, π0.5 reached a strict streak in 96 vs. π0-FAST in 90. At the end the counts were 76 vs. 79. **Which endpoint is reported changes the observed ordering.** The registered endpoint remains terminal strict; a first-hit stop would hide failures to preserve the result. These are descriptive counts, not a statistical superiority test.

| Native policy | Ever strict /100 | Terminal /100 | Lost / failures | Lost after strict20 | Goal held with contact | C2 lost / failures | C3b /40 | C5b /25 |
|---|---:|---:|---:|---:|---:|---:|---|---|
| CogACT | 88 | 81 | 7/19 | 7 | 11 | 0/29 | 40 → 34 → 31 → 28 | 25 → 25 → 4 → 1 |
| GR00T | 86 | 63 | 23/37 | 10 | 24 | 12/56 | 40 → 31 → 29 → 17 | 25 → 25 → 6 → 4 |
| INTACT-zero | 83 | 68 | 15/32 | 11 | 10 | NC | 38 → 2 → 1 → 1 | 24 → 24 → 16 → 4 |
| MolmoAct2 | 98 | 85 | 13/15 | 11 | 12 | 0/37 | 40 → 37 → 37 → 31 | 25 → 25 → 11 → 4 |
| OpenVLA-OFT | 51 | 33 | 18/67 | 17 | 22 | 12/75 | 35 → 33 → 31 → 24 | 21 → 21 → 6 → 0 |
| π0.5 | 96 | 76 | 20/24 | 17 | 13 | 6/41 | 40 → 39 → 39 → 34 | 25 → 25 → 6 → 3 |
| π0-FAST | 90 | 79 | 11/21 | 9 | 1 | 3/32 | 40 → 37 → 36 → 32 | 22 → 22 → 7 → 0 |
| SmolVLA | 56 | 53 | 3/47 | 3 | 10 | 1/65 | 32 → 22 → 22 → 14 | 20 → 20 → 10 → 2 |
| TBD-VLA | 95 | 71 | 24/29 | 17 | 19 | 11/35 | 40 → 37 → 37 → 23 | 25 → 25 → 9 → 2 |
| UniVLA | 77 | 54 | 23/46 | 11 | 23 | 7/56 | 39 → 29 → 28 → 16 | 24 → 24 → 9 → 2 |

Columns 2–6 are clean only. `Lost` means at least one strict window **and** a non-strict endpoint. C3b is confirmed drop → regrasp → relift → strict **with** relift. CogACT, OFT and π0-FAST each also have one confirmed-drop strict endpoint without the relift flag. C5b is first subgoal → observable after interruption → undo or return → strict **despite** that event. Do not make relift a requirement for success or label every return as a memory failure. Neither the original training coverage nor an architectural ceiling is identified here.

**Audit trail.** The private extractor uses the 024 gates, source identities, CPU verdicts and exact row-level strict bits, then checks the existing cards' event counts. `--private BASE STEP08 --projection NEW_FILE` requires the original private archives. The default public command needs no private files. It checks the projection SHA-256, the [frozen ternary ledger](../codex-024-b3/ten_policy/ledger.json), modality exclusions, cards and event counts, and rebuilds the summary. It does not independently attest to the simulator or the private files. The digest over each model's shard names and LF-normalized file hashes is newly recorded, not a historical commitment.

Each projection has 560 entries in manifest order. A null row means NC. Otherwise fields are first touch, bilateral streak, goal and strict times; first monitored stable grasp time; first-grasp class (0 none, 1 requested set, 2 other/multiple); terminal goal maintained; any monitored terminal contact; `strict20` (null without follow-up). C3b appends trigger time, confirmed drop, regrasp, relift. C5b appends trigger time, undo, recontact. Missing event times are null. Terminal strict comes from the frozen ledger and must agree with goal/contact. No images, instructions, weights or action arrays are exported.

## Can the Stage 8 repair pools also identify the effect of training coverage?

**No.** The registered 8B contrast still uses the exact historical doses. This separate check asks if the same demonstrations could double as a matched, full-trajectory training × architecture experiment. It inspects only the two exact, previously verified dev manifests, not the original motions or images. To reproduce the counts from the [non-linguistic projection](dev_pairing.json), run `python experiments/shared/codex-030-benchmark-execution/dev_pairing.py`.

| Pool | Episodes | Unique (source, init, cell) | Unique (source, init) | Same-init original + swapped, for A / B | Full quartets by dev task 0 / 1 / 2 |
|---|---:|---:|---:|---:|---:|
| `P_onmanifold_swap_e1` | 80 | 80 | 32 | 29 / 9 | 0 / 8 / 0 |
| `P_onmanifold_drop_recov` | 80 | 80 | 38 | 24 / 9 | 0 / 2 / 0 |

The [historical merger](../stage8-smolvla-onmanifold-bootstrap/merge_onmanifold_pools.py) sums unique initial states **within** task/cell shards. Its total of 80 per pool is not 80 different source initializations per pool. There are 31 common source-initialization keys and 39 in the union, not 160 independent scenes. The source key is not a claim that two post-intervention simulator states are identical. The different teachers and handoffs (36 vs 130) must not be pooled as controls. Neither begins at home.

For a future causal contrast, split on source and initialization before constructing cells; reserve disjoint validation groups; use only allowed targets in both layouts, an identical start and demonstrator, and match observation, motion and training budgets. This needs a separate registration and fresh eligibility checks. The current evidence says nothing about what was in a policy's pretraining corpus.

## Can one teacher reach both targets from the same home state?

A developer needs aligned examples before comparing training coverage with a change in architecture. The [two-stage screen](../2026-12-24-codex-030-benchmark-execution.md) asks about **physical feasibility**, not model performance. It does not modify the Core, Stage 8B, or any diagnostic denominator.

The three development sources use targets `0→2`, `1→0`, `2→1` (source target → another development target already in the scene). Only the two targets' XY coordinates are exchanged. Within a layout, the two target choices must start from **exactly the same simulator state**. All 150 archived source states have different digests. Before constructing cells we assigned indices 20–39 per source to a potential demonstration pool and 40–49 to a separate development validation pool. These 90 source keys are disjoint from Core and the two recorded intervention pools. This does **not** establish absence from pretraining or other data. The three pairs share objects.

1. [Initial-load screen](dev_home.json): all 180 layouts exceeded the 10 mm 3D motion bound in the first ten steps. No teacher execution took place. This is an exclusion count, not 360 failed actions or evidence that a target is unreachable.
2. The separate post-wait screen follows [003's two-window check](../codex-003/check_wait.py). It reproduces the first-window flag, checks horizontal drift and checks 3D stability, contact and goal status over ten **additional idle diagnostic steps**. The teacher does not receive those extra steps. For each target, reset and repeat the ten standard wait steps, then match the step-10 hash from the stability check before starting the 235-step [004 controller](../codex-004/oracle.py). The teacher uses privileged state and is **not** an evaluated policy.

Each attempted cell is stored in `summary.fields` order. `held`, `lifted` and `carried` are first event steps (null if absent); `settled` is the final contact-free in-basket streak during release/retreat/settle. Eligibility requires the correct first stable choice, lift, transport, strict release, the partner outside throughout the last ten steps, and no three-step collateral contact streak. `strict20` is reported only with a full follow-up opportunity. `flags` may overlap. All four cells must qualify; no substitution or screening on a tested policy. This teacher filter is not a new success definition for a VLA.

```bash
# Repository root. Offline: Python 3.10+, no renderer or model required.
D=experiments/shared/codex-030-benchmark-execution
python "$D/dev_home.py" --inputs-only
python "$D/dev_home.py"        # original exclusions
python "$D/dev_home_wait.py"   # secondary screen, pinned to those exclusions
python -m unittest discover -s "$D" -p 'test_dev_home.py'

# Optional new simulation: use the matching 003/004 assets and simulation environment.
# This specific entry point selects only the three development tasks; do not run a suite-wide script.
CUDA_VISIBLE_DEVICES='' OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 NUMBA_DISABLE_JIT=1 \
  python "$D/dev_home_witness.py" --post-wait --workers 12 --out new-wait.json
python "$D/dev_home_wait.py" new-wait.json
```

### Results after the standard wait (teacher only)

[Recorded events and window checks](dev_home_wait.json) · [Rebuild](dev_home_wait.py) · [Headless execution](dev_home_witness.py)

All 180 layouts again moved more than 10 mm during initial settling. The largest 3D displacement was 43.373 mm, but the largest horizontal displacement was only 0.9971 mm. All had a negative initial floor contact distance. **After the standard wait**, all 180 passed the unchanged 10 mm stability check (maximum residual displacement below 0.000001 mm). Each target started from the corresponding step-10 state, not the end of the extra check. A check beginning at load time would have excluded every usable development example here.

| Development source and other target | Potential training groups | Separate validation groups | Qualified teacher runs | `strict20` of `followed` |
|---|---:|---:|---:|---:|
| 0 → 2 | 20/20 | 10/10 | 120/120 | 120 of 120 |
| 1 → 0 | 20/20 | 10/10 | 120/120 | 120 of 120 |
| 2 → 1 | 20/20 | 10/10 | 120/120 | 120 of 120 |

This gives 60 potential training and 30 validation **source groups**, not 360 independent scenes. No cells were replaced. There are no rendered demonstrations or trained models in this result. It establishes that both requests are feasible in both layouts, not that a camera can distinguish them, a learned policy can execute them, or a particular model lacks training or representational capacity.

## Are the paired policy inputs controlled, and can each camera see both objects?

Run `python experiments/shared/codex-030-benchmark-execution/dev_views.py` and `python experiments/shared/codex-030-benchmark-execution/dev_visibility.py` to check the two numeric projections. No images, masks or policy weights are needed. The first projection contains two independent resets per layout. Each row gives step-10 state, external RGB, wrist RGB and state8 digests, then the two visibility checks. The second contains just the two pixel counts per camera at each reset in the same order. A missing mask is **not** an invisible object.

- All 360 starts matched the independent physics witnesses. A/B had identical two-view and proprioceptive tensors in 180/180 layouts. Swapping XY changed both RGB arrays but not state8 in all 90 pairs. The selector changes outside the simulator; this does not exercise a tokenizer.
- Rerendering after `forward()` did not verify a single mask. We kept the abstentions. In a separate run the sensor's original render, a same-call geometry mask and an immediate RGB repeat were paired before any further physics update. Each original tensor and start was checked against the first run. The projected counts agree across both resets for all 180 layouts per view.
- Both targets have nonzero external pixels in **180/180** layouts (minimum 86 pixels per object) vs **168/180** at the wrist. Exposure is not recognition. Report missing evidence separately from a wrong choice; never drop the other 12 layouts to inflate success. No masks or simulator state reach the policy.

## Did the object stay in the same grasp all the way to release?

The optional [motion supplement](../../../docs/vla_diag_quickstart.md#6-opt-in-to-same-object-motion-events-on-a-new-run) adds no policy inputs. It verifies per-target geometry and contacts at each step in a new independent CPU replay. To reconstruct the report offline:

```sh
D=experiments/shared/codex-030-benchmark-execution
python scripts/vla_diag.py verify --out "$D/motion_smoke"
python scripts/vla_diag.py motion --out "$D/motion_smoke"
python scripts/vla_diag.py attempts --out "$D/motion_smoke" --markdown
python -m unittest discover -s "$D" -p test_motion.py
python -m unittest discover -s "$D" -p test_attempts.py
```

This is one paired SmolVLA smoke rerun. Both action hashes, handovers, exact terminal states and scores are identical to the original pair. The difference is what an evaluator can now say:

| Request | Stable grasp / lift / transport | First bilateral break | First three clear frames completed | Terminal strict |
|---|---|---:|---:|---|
| Original | 48 / 52 / 59 | 73 | 91, **different** attempt (stable at 76) | Yes |
| Rebound | 53 / 55 / 63 | 89 | 94, same attempt | No |

The original succeeded despite a contact break. The rebound completed an uninterrupted measured path to disengagement, achieved ten strict frames by step 101 and held another 20, but touched the bowl in four of the last ten frames. A single uninterrupted path is **neither required nor sufficient** for these observed outcomes. Neither row identifies intent, general skill, or a mechanism. Legacy runs still return `not_observed` for motion.

[The attempts view](../../../docs/vla_diag_quickstart.md#what-happened-after-each-carry) separates **carried grasps**, **transported target occurrences** and **episodes**. The first row has one carry, interrupted by a new stable grasp (`later_different_attempt` at the target level), and a strict endpoint. The second has one carry with `clear3` and a lost endpoint. These are two example episodes, not rates for a policy. Omit `--markdown` for all six endings by forced-open overlap and the complete endpoint matrix including empty cells. A subsequent grasp need not imply failure or recovery.

After the corresponding full projections pass their original checks, `python "$D/motion_projection.py" repeat --report attempts` and `python "$D/motion_projection.py" changes --report attempts` return the same view keyed by run. `--report attempts-markdown` renders the per-run tables. These views do not change the existing motion report, control policy or score.

### Independent transport check (05f)

```sh
D=experiments/shared/codex-030-benchmark-execution
# No GPU or private data. Includes the two motion examples and a synthetic full grid.
python -m unittest discover -s "$D" -p test_motion_witness.py
# Each command below requires the corresponding audited full projection:
python "$D/motion_projection.py" repeat --report attempts | python -I -S "$D/motion_witness.py" 05d
python "$D/motion_projection.py" changes --report attempts | python -I -S "$D/motion_witness.py" 09b
```

The [standard-library check](motion_witness.py) independently counts sets of attempts, target occurrences and episodes. It compares every probe with the submitted JSON, including empty cells and the forced-open split. The recorded attempt spans the stable grasp through `clear3` inclusive, the tick before the next stable grasp or the horizon. It may extend beyond the first bilateral break. The C3b overlap flag must agree with intersection with ticks 1 through 15 **after** the trigger, including attempts without transport. These checks cannot derive a contact trace, verify displacement distances from timestamps or establish intent. The original private replay and file checks remain required.

The published `05d` Core repeat contains all `560` requests. It reran the physics with motion logging on the same starts, adding **no independent samples**. Non-timing fields shared with `03`, including handovers, terminal states and scores, match exactly. The paired comparison has zero strict gains or losses. The pinned projection is `motion_core.json` (SHA-256 `925c455ef57bf2ea97cb1d4acaf3a6199e8cdf6dd0a4c3277c2c8b930616c7c3`). Reproduce the public checks with `python "$D/acceptance.py"`.

## Training coverage versus a visual-language connection: matched inputs

See the [preregistered comparison](factor_protocol.md) and run `python experiments/shared/codex-030-benchmark-execution/dev_corpus.py` to verify the **assignment and receipt summary**, not to regenerate images. We use only the 60 training-pool source keys. Paired demonstrations have both target requests, start at home and last 235 ticks. A fixed hash assigns ten groups per source to layout replacement. We collected the union, not duplicate videos:

| Condition | Original / swapped episodes | Total frames | Per target | Distinct action sequences within condition |
|---|---:|---:|---:|---:|
| D0 | 120 / 0 | 28,200 | 40 each | 120 |
| D1 | 60 / 60 | 28,200 | 40 each | 120 |

The two conditions intentionally share 60 original episodes. All **180** distinct trajectories passed private action-only CPU replay, including every physics state, object finger mask and predicate digest. These are privileged teacher demonstrations, **not policy results**. `dev_corpus.json` contains only indices, counts and fingerprints. The private training inputs contain two RGB views and eight sensor values plus the supervised actions. The prompt is generated from one of three target indices. No evaluator features are policy inputs.

**Precision matters.** The external worker casts the individual pose arrays to float32 before converting the quaternion to axis-angle. On 68/180 handovers this is not bitwise equivalent to computing `state8` directly from the simulator arrays. Both conventions passed the within-group equality check; training and evaluation must both use the worker convention. The raw and transported digests are not interchangeable.

## Matched validation: did better swapped choices mean a repair? (07c)

[Full calibration card](factor_card.md) · [Compact projection](factor_projection.json) · [Training receipts](factor_training.json) · [Preregistered protocol](factor_protocol.md)

**No broad repair was demonstrated.** Under native attention (A0), replacing half the demonstrations with swapped layouts (D1 vs D0) produced 33 more correct first grasps after a swap and 33 fewer in the original layout. For the same 30 starts, **no block** got the first grasp right on all four requests at any start. The improvement in one layout did not establish correct binding across layouts.

Counts below use the 1,200-step snapshots. Each trained row sums the three fixed training seeds (60 requests per layout and 20 clean sentinels per seed). The two zero-step baselines ran once each. These are repeated measurements, not extra independent starts. `First` counts the requested object as the first stable grasp. `Strict` is the terminal criterion.

| Path and data | Original first | Swapped first | Original strict | Swapped strict | Clean sentinels |
| --- | ---: | ---: | ---: | ---: | ---: |
| A0 before training | 30/60 | 8/60 | 29/60 | 8/60 | 11/20 |
| A0D0 | 67/180 | 12/180 | 9/180 | 2/180 | 1/60 |
| A0D1 | 34/180 | 45/180 | 1/180 | 18/180 | 2/60 |
| A1 before training | 30/60 | 9/60 | 28/60 | 8/60 | 10/20 |
| A1D0 | 65/180 | 8/180 | 7/180 | 2/180 | 3/60 |
| A1D1 | 35/180 | 45/180 | 3/180 | 13/180 | 1/60 |

- **Which baseline?** Across paths, D1 minus D0 was +19.44 percentage points for swapped first choice (conditional 95% interval +12.50 to +26.11) but -17.50 for original first choice (-26.94 to -8.33). Original collateral contact (`other_run3`) rose by 32.50 points. Swapped strict completion was 7.50 points higher than D0, yet **below the corresponding zero-step baseline** by 3.33 points at A0 and 6.11 at A1. All four trained conditions lost 45.00 to 53.33 points on their small clean sentinel sets relative to their own initial path.
- **Which path?** A1 blocked only visual queries reading language keys. The average A1 minus A0 difference on swapped first choice was -1.11 points (-6.67 to +2.50); the interaction was +2.22 (-3.89 to +9.44). Before training, the path gap was +1.67 points. This does not establish equivalence, an architectural ceiling, or the contents of pretraining.
- **Why no attribution?** All 24 trained snapshots reduced fixed-noise loss but **none** reached the prespecified 9/12 first-grasp threshold on training starts (best 8/12). The three coverage contrasts met the direction check, not the fit check. All seven response labels remain `not_identified`. No failure was removed. The 450-step and 1,200-step checkpoints share training histories.

All 26 blocks passed the private rollout and CPU replay checks: 3,120 validation requests, 324 training-start controls and 520 clean sentinels, kept separate. The final run reused 23 re-audited blocks after migration and completed three missing ones. No interrupted fragment entered the projection. The public arithmetic checks cannot reauthenticate images, weights or raw rollouts. This is a three-pair development study, not a replacement Core score.

### Were these the same requests? (12c, post hoc)

**Only 6 of the 39 newly correct swapped first grasps coincided with losing the same original request** under A0 at 1,200 steps. The equal and opposite net changes (+33 and -33) conceal turnover: 39 gains and 6 losses after the swap, 8 gains and 41 losses before swapping. Among the other 33 swap gains, 31 were incorrect in the original layout under both policies, one became correct there too and one stayed correct. No same-request exchange can be inferred from net counts alone.

```sh
d=experiments/shared/codex-030-benchmark-execution
python "$d/factor_binding.py" --changes --markdown
# Separate Core example, not a replication on the development starts:
python "$d/motion_projection.py" changes --pair A0D0-to-A0D1 --report binding-markdown
```

Each row compares D0 to D1 at the **same** attention path, budget, training seed, source, start and target. Each metric uses 180 repeated measurements (30 starts x 2 targets x 3 matched seeds). The last column for each metric counts the overlap among swapped gains, **not** among all requests. A dash means no eligible gains.

| Path / step | First: original + / - | First: swapped + / - | Also lost original | Strict: original + / - | Strict: swapped + / - | Also lost original |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| A0 / 450 | 5 / 47 | 12 / 6 | 5/12 | 4 / 7 | 3 / 4 | 0/3 |
| A0 / 1,200 | 8 / 41 | 39 / 6 | 6/39 | 0 / 8 | 17 / 1 | 0/17 |
| A1 / 450 | 5 / 49 | 13 / 7 | 4/13 | 1 / 8 | 0 / 1 | - |
| A1 / 1,200 | 9 / 39 | 41 / 4 | 1/41 | 3 / 7 | 12 / 1 | 0/12 |

Omit `--markdown` for matrices by seed and source. This question was added **after** seeing the margins. A matched overlap is not a causal tradeoff. No new trials or gates were added. On the separate 09b Core comparison, A0D0 to A0D1 gained one swapped first choice and lost three among 50 matched target-start units. No swapped strict endpoint was gained. The [same diagnostic](../../../docs/vla_diag_quickstart.md#does-the-first-grasp-follow-both-requests) is available for new full Core self-checks via `binding --before`.

### Reproduce the registered readouts

[Design and gates](factor_protocol.md) · [Public readout](factor_statistics.py) · [Private physical audit](factor_rollout_audit.py)

```sh
d=experiments/shared/codex-030-benchmark-execution
python -m unittest discover -s "$d" -p 'test_factor_statistics.py'
python "$d/factor_statistics.py" --full
python "$d/factor_card.py"
```

The second command rejects missing, duplicate or reordered blocks, unmatched noise streams, changed training bindings and impossible event sequences. It cannot reauthenticate raw observations, actions or weights from public fingerprints. Read `runs` for per-seed, per-pair counts and training-pool controls. `strict_by_first` partitions the strict successes by the first stable object, including no grasp. `strict20` counts only followed cases; the denominator is `followed`, not all requests. Original and swapped each have 60 requests per checkpoint. Only the 1,200-step **swapped requested-object first choice** is primary. The 20 fixed clean sentinels are not the 100-episode Core clean score.

In `effects`, differences are fractions, not percentages. Each interval uses the same 10,000 crossed seed and within-stratum source draws for both doses and all conditions, keeping A/B together. `strata` and `leave_one_out` follow the pair or suite order in `paired_bootstrap`. Each `change_vs_own_zero` uses the corresponding untrained mask. A positive response to coverage is not evidence that pretraining lacked the skill. A negative response to masking does not establish a general architectural ceiling. Check fit, costs and the zero-step gap even if a contrast clears its descriptive gate. Opposite signs in individual pairs still matter.

### Independent arithmetic check (07e)

With only the code and published training receipts, run the in-memory **synthetic** regression:

```sh
python -m unittest discover -s "$d" -p 'test_factor_witness.py'
```

Cross-check the full 26-block projection with the [independent implementation](factor_witness.py):

```sh
python "$d/factor_statistics.py" --full | python "$d/factor_witness.py"
```

The witness reads JSON from stdin (or `--report <file>`). It reconstructs the 3,120 development requests, 324 fitting checks and 520 clean sentinels separately, including the overlapping D0/D1 controls at zero updates. It checks first choice jointly with strict completion, each training run's fit gate, seven conditional response labels and 238 estimates with their intervals. Instead of multiplying resampling weights, it indexes repeated cell positions directly, keeping both requests together. It uses the registered random stream, not a second independent sample. Gate signs are checked before rounding, including when an interval touches zero. The integrated acceptance check pins the published inputs separately. Agreement verifies arithmetic, not training provenance, physical correctness or a model's root cause.

### Is the right request linked to the right endpoint? (12b)

Correct first-grasp counts in each layout can survive a mistaken pairing of starts. The [independent quartet check](factor_binding_witness.py) reconstructs the validation keys separately from the evaluator, excludes fitting controls and uses set intersections to verify the full original-by-swapped matrix and joint endpoint counts for each source and block. The [readable card](factor_card.py) runs both 07e and 12b before printing anything. It shows all seven contrasts, fitting failures, strict and collateral changes, and all 26 blocks without ranking them.

```sh
# Always available: synthetic controls only, including swapped partners with unchanged margins.
python -m unittest discover -s "$d" -p 'test_factor_card.py'
# The complete published projection, including every fit failure:
python "$d/factor_binding.py" | python "$d/factor_binding_witness.py"
python "$d/factor_card.py"
```

Each block reuses **the same 30 starts**. The three four-way counts overlap: correct first choices on all four requests, strict endpoints on all four, and their intersection. They are not extra samples or a new success criterion. Use `acceptance.py` to verify the published projection's digest separately; agreement between two calculations cannot authenticate a changed input.

### Offline fit receipts (07b)

`python experiments/shared/codex-030-benchmark-execution/factor_statistics.py --training-only` checks the [public training receipts](factor_training.json), pairing, exposure schedules and 24 distinct snapshot IDs. The private audit rehashed checkpoint files, checked all 14,400 updates and matched each saved history to the final run. For the 12 runs, the median of each run's mean loss on its 12 training control frames was 1.48974 at initialization, 0.08495 at step 450 and 0.05059 at step 1,200. Every run had lower loss at both budgets than at initialization. The controls follow each arm's training layout; these absolute levels are **not** a between-arm efficacy test. This does not establish successful grasps, recovery or retention, and the closed-loop fit gate cannot be passed with these numbers alone.

## Paired policy changes: audit path

### Did either update gain strict successes? (09b)

**No new strict endpoints relative to the matched zero-step policy in any of the 12 probes.** This is one prespecified SmolVLA example, not a general result about fine-tuning. [Rebuild from the public events](policy_changes.json) without a GPU:

```sh
d=experiments/shared/codex-030-benchmark-execution
python "$d/acceptance.py" --available
python "$d/motion_projection.py" changes
python "$d/motion_projection.py" changes --report markdown --pair zero-to-A0D1
python "$d/motion_projection.py" changes --report binding-markdown --pair zero-to-A0D0
python "$d/motion_projection.py" changes --report attempts-markdown
python "$d/core_recount.py" 09b
```

The columns below always follow **zero / A0D0 / A0D1**, with 560 matched requests per version, zero NC, 1,680 exact CPU replays and six separate smoke checks. The [two snapshots](factor_training.json) use the native A0 path, seed 60701 and 1,200 updates. D0 kept all original positions; D1 swapped half the training starts for both instructions. Each used 120 demonstrations (28,200 frames). All three evaluations use SDPA, ten actions per replan and the same reset seed 60500. Use **this** zero, not 03: even with identical clean totals the two adapters have different coverage. These snapshots also appear in 07c, which uses a different development environment. Do not pool the studies.

| Probe | Requests per version | Terminal strict | Other contact (`other_run3`) | Carry and clear for all targets |
|---|---:|---:|---:|---:|
| `s0` | 100 | 53 / 1 / 3 | 14 / 26 / 28 | 63 / 1 / 4 |
| `C1_spatial` | 55 | 1 / 0 / 0 | 28 / 17 / 18 | 5 / 0 / 0 |
| `C1C2_swapped_B` | 25 | 3 / 0 / 0 | 6 / 18 / 20 | 5 / 0 / 0 |
| `C2_rebind` | 80 | 14 / 1 / 2 | 46 / 45 / 42 | 16 / 1 / 2 |
| `C3a_displacement` | 40 | 0 / 0 / 0 | 6 / 19 / 17 | 1 / 1 / 1 |
| `C3b_grasp_slip` | 40 | 16 / 0 / 0 | 2 / 18 / 17 | 18 / 0 / 2 |
| `C4a_exo_target_occl` | 40 | 17 / 0 / 0 | 12 / 16 / 12 | 19 / 0 / 0 |
| `C4a_exo_bg_ctrl` | 40 | 19 / 0 / 0 | 7 / 11 / 9 | 24 / 1 / 0 |
| `C4b_wrist_blackout` | 40 | 0 / 0 / 0 | 0 / 0 / 0 | 1 / 0 / 0 |
| `C4c_proprio_offset` | 40 | 25 / 0 / 2 | 7 / 9 / 10 | 24 / 0 / 2 |
| `C5a_transient_occl` | 35 | 12 / 0 / 0 | 1 / 4 / 9 | 11 / 0 / 1 |
| `C5b_subgoal_interrupt` | 25 | 9 / 0 / 0 | 1 / 0 / 0 | 13 / 0 / 0 |

| Clean, same 100 starts | Kept | Lost | Gained | Neither |
|---|---:|---:|---:|---:|
| zero to A0D0 | 1 | 52 | 0 | 47 |
| zero to A0D1 | 3 | 50 | 0 | 47 |
| A0D0 to A0D1 | 1 | 0 | 2 | 97 |

- **Coverage:** Tasks with at least 1, 2, 3, 4 or 5 clean successes out of five starts were `[16,14,12,8,3]`, `[1,0,0,0,0]` and `[2,1,0,0,0]` out of 20. A0D1 gained two clean, one rebind and two proprioception-offset endpoints over A0D0. Each was already successful at zero. Count separately: different probes reuse starts.
- **Where performance changed:** Among 110 requested target occurrences on 100 clean starts, touch, stable grasp, lift, transport and three clear frames after transport in the same attempt numbered `[105,92,91,90,71]`, `[43,15,12,11,1]` and `[51,22,18,17,4]`. The difference was visible before release. Complete paths coincided with terminal strict on 47, 0 and 1 starts. Paths are neither required for scoring nor evidence of intentional release. Clean `strict20 / followed` was 55/56, **no opportunity**, 1/1; subsequent losses were 3/55, **undefined**, 0/1.
- **Binding:** On 25 complete quartets, in order original A, original B, swapped A, swapped B, correct first-object counts were `[20,3,0,12]`, `[0,0,3,0]`, `[4,0,1,0]`. Strict counts were `[18,0,0,3]`, then all zeros in both updates. No quartet had four correct first choices or four strict endpoints. Both updates lost all 18 successful clean anchors for this subset. Two of the three lost swapped-B successes also lost clean. With no new swapped-B successes, clean loss **conditional on gaining swapped B** is undefined, not zero.
- **Recovery:** Of 40 slip requests per version, confirmed drops, regrasp, relift and terminal strict after a drop numbered `[33,23,23,16]`, `[5,3,3,0]`, `[7,6,6,0]`. Restricting to drops confirmed on both sides of each comparison leaves five per pair. Each update went from 2/5 to 0/5 relative to zero; comparing updates gives 0/5 to 0/5. These small intersections are not the unconditional rate.

### Where did the lost clean successes stop? (05g, post hoc)

On the same 100 clean starts, both updates lost many successes **before stable grasp of all targets**. The table conditions on losing terminal strict success. A new grasp gap means all targets had stable grasps before, but at least one lacked a stable grasp after. The last column contains six exclusive counts on the new run: missing touch on at least one target, touch only, grasp, lift, transport, and carry with three clear frames. All but the first require every target to reach the milestone. The single- and multiple-target rows partition the all-target-count row.

| Update vs zero | Targets | Losses / starts | New grasp gap / losses | Last common milestone after update |
|---|---|---:|---:|---|
| A0D0 | All | 52/100 | 47/52 | 36, 11, 1, 0, 4, 0 |
| A0D0 | Single | 47/90 | 42/47 | 31, 11, 1, 0, 4, 0 |
| A0D0 | Multiple | 5/10 | 5/5 | 5, 0, 0, 0, 0, 0 |
| A0D1 | All | 50/100 | 46/50 | 30, 16, 2, 0, 2, 0 |
| A0D1 | Single | 45/90 | 41/45 | 25, 16, 2, 0, 2, 0 |
| A0D1 | Multiple | 5/10 | 5/5 | 5, 0, 0, 0, 0, 0 |

On neither set of losses did a new run reach a strict window and then lose it, or preserve a complete path on every target. Neither update gained any clean endpoints over zero. A0D1 gained two over A0D0, losing none. Both gains were on single-target tasks with transport but no same-attempt clearance on A0D1. A complete path is not required for success. An empty gain or loss group has undefined rates. These comparisons reuse 09b, not new trials; they do not explain why grasps disappeared.

```sh
d=experiments/shared/codex-030-benchmark-execution
for pair in zero-to-A0D0 zero-to-A0D1 A0D0-to-A0D1; do
    python "$d/motion_projection.py" changes --report attempt-changes-markdown --pair "$pair"
    python "$d/motion_projection.py" changes --report attempt-changes --pair "$pair" | python -I -S "$d/attempt_change_witness.py" "$pair"
done
```

The [self-service command](../../../docs/vla_diag_quickstart.md#where-did-motion-change-on-the-same-requests) and the public projection produced identical paired tables. The [second implementation](attempt_change_witness.py) intersects sets of manifest indices from compact columns and checks each cell, including empty groups. It does not reconstruct raw trajectories.

### What the projections verify

Use [the self-service comparison](../../../docs/vla_diag_quickstart.md) on **your own** two complete bundles. The following study-specific projections are just a way to reproduce the example **after** private verification without redistributing full ledgers. They are not inputs to the private `verify` command.

- [External projection](external_projection.py) records a position in the fixed applicable manifest, a handover digest for each position, first-event times, a small set of score and intervention fields, and the report IDs. The non-timing ledger hash commits to the ordered private rows except replan latency and the motion supplement. It cannot be independently recomputed from these public fields.
- [Independent recount](core_recount.py) reads the compact columns and the frozen manifest directly with Python's standard library. After each full panel is published, `python "$d/core_recount.py" 03` (or `05d`, `09b`) emits an independent arithmetic check: clean task coverage, per-probe gains and losses, terminal and follow-up losses, collateral contact, confirmed drop recovery, and swap first grasp × strict in all and original-success quartets. It keys trials by source and start, not file order. It is intentionally limited to these complete **zero-NC** panels. The enclosing `acceptance.py` checks the pinned files and requires agreement with the production card and stage tables. Neither calculation reconstructs trajectories from counts.
- [Motion projection](motion_projection.py) adds per-target touch and attempt events, not images, trajectories, per-tick contacts, or a new scoring rule. `repeat` checks agreement of two runs of one external adapter (with and without instrumentation), including the private-ledger commitments. `changes` requires exactly **zero**, **A0D0** and **A0D1**, as bound to the first seed and the 1,200-update budget in [the training receipts](factor_training.json). It reconstructs all three paired comparisons without treating a different baseline implementation as zero-step. Each private bundle must first pass the full replay and card audit; shared handovers are required on every common ID.
- With the corresponding complete projections, run `python "$d/external_projection.py"`, `python "$d/motion_projection.py" repeat`, or `python "$d/motion_projection.py" changes`, with `d=experiments/shared/codex-030-benchmark-execution`. Add `--report card` or `--report stages` for details. The motion tool also accepts `--report motion` and `--report changes`. Partial results and smoke runs cannot be used as Core. To test this logic on the two public smoke fixtures right now: `python -m unittest discover -s "$d" -p 'test_motion_projection.py'`.

This is paired behavior on registered requests, **not generalization to novel objects**, a ranking, or evidence about an unobserved pretraining set. Only the separate multi-seed development study has the matched attention intervention and exposure controls. Do not pool new and old runs, smoke and Core, or the same clean anchor across different probes.

### Independent check of policy changes (09c)

```sh
d=experiments/shared/codex-030-benchmark-execution
# Arithmetic control: compare 03 with itself. No additional episodes.
python -I -S "$d/change_witness.py" 03
# Run each line only after the corresponding complete panel is published:
python "$d/motion_projection.py" repeat --report changes | python -I -S "$d/change_witness.py" 05d
python "$d/motion_projection.py" changes --report changes | python -I -S "$d/change_witness.py" 09b
```

The [independent check](change_witness.py) reads compact event columns and the frozen manifest with the standard library. It verifies the full comparison JSON, including the direction of change, against intersections of source and start IDs. Use `--report FILE` instead of stdin for a saved comparison. `acceptance.py` also checks the published file hashes. The witness checks arithmetic, not the identity of a private checkpoint or the physics of a rollout.

In `by_probe.C1C2_swapped_B.probe_by_clean_before_after`, row `01` is the set of newly successful swapped-B requests. Column `10` of that row counts how many **of those same starts** lost clean strict success. The four columns separate clean failure on both versions (`00`), improvement (`01`), regression (`10`) and success on both (`11`). Neither the two marginal scores nor the total number of clean losses determines this count. The 25 swapped-B anchors are a subset of the 100 clean starts. Report each probe separately. For C3b distinguish drops confirmed under each policy from the intersection of both sets. Conditional rates without common opportunities remain null.

## Tool routing: rule reversal and physical feedback are different tests (08b3)

On the same four starts of two development tasks, Qwen3-VL-8B-Instruct changed skills on **8/8** reversed grip rules. Only **3/8** pairs were correct in both directions. Neither 2B nor 8B changed skills in **any of six** comparisons where the grip state changed and the rule stayed fixed. This is a distinction between observed responses, **not** a claim about how either model was trained.

```sh
d=experiments/shared/codex-030-benchmark-execution
python scripts/vla_diag_route.py "$d/route_2b.json" --compare "$d/route_8b.json"
python -m unittest discover -s "$d" -p 'test_matched_routing.py'
```

The [2B](route_2b.json) and [8B](route_8b.json) runs each used a dedicated upper GPU plus a second same-model GPU for rendering and a frozen π0.5 expert (execute five actions, reset to 60100). Each decision sees two images, a request and a two-skill menu, not task metadata or contact labels. The upper layer acts **once** at tick 20 (spatial) or 70 (grip); each branch ends at 300. Each online decision has a separately run forced-opposite branch with identical prefixes. All 48 branches passed private CPU checks and matched the [single-device control](../codex-028-rua-fork/README.md) **by skill**. The dual-device 2B returned the same 144 answers as the earlier control. Do not count the control again. The public command rechecks event records and commitments, not the images or physics.

| Upper / primary requests | Correct skill | Strict | Keep original¹ | Gray input¹ | Failed wrong choices rescued by opposite | Correct but failed | Both branches failed |
|---|---:|---:|---:|---:|---:|---:|---:|
| 2B / spatial | 1/4 | 0/4 | 1/4 | 0/4 | 3/3 | 1 | 1 |
| 8B / spatial | 0/4 | 0/4 | 1/4 | 0/4 | 3/4 | 0 | 1 |
| 2B / grip | 3/8 | 3/8 | 4/8 | 2/8 | 2/5 | 0 | 3 |
| 8B / grip | 3/8 | 2/8 | 4/8 | 2/8 | 3/5 | 1 | 3 |

¹ Lookups using the two observed branches, not additional physical trials. All replies were valid. On grip, replacing 2B with 8B changed four online choices: two corrections and two regressions, one strict gain and two strict losses. Endpoints are judged by the requested destination, not by the returned word. Neither family cleared the prespecified gain over **both** baselines with a unique correct win. This does not justify formal Pace testing or a model ranking.

| Paired question | 2B changed | 2B both correct | 8B changed | 8B both correct |
|---|---:|---:|---:|---:|
| Same images, left versus right | 6/8 | 4/8 | 7/8 | 4/8 |
| Same instruction, mirror only the external image | 2/8 | 2/8 | 1/8 | 1/8 |
| Same images, reverse the grip rule | 0/8 | 0/8 | 8/8 | 3/8 |
| Fixed rule, grip criterion actually changed | 0/6 | 0/6 | 0/6 | 0/6 |

There are only **three** clean/slip pairs with changed three-frame bilateral contact; each is asked under two rules. A fourth pair did not change state at the fork. The 132 shadow calls per upper include these controls and overlap with the primary grid. They are not independent episodes. In the 16 real-image grip requests (including the primaries), 2B always chose PLATE; 8B always picked the destination named in the positive clause, even with gray images. Both answered NO on all eight standalone grip questions. When literally told which skill to call, both selected it 24/24 times, but only 17/24 corresponding branch lookups finished strictly. Thus parsing a tool name, following a rule, reacting to the state, and executing the skill must be reported separately. A one-time RGB query need not reveal three consecutive frames of contact. This development result does not establish absence of feedback ability in general.

### Can the router apply the rule when the state is explicitly stipulated? (08c)

This **post-hoc language control** followed the feedback result above. An earlier single-frame choice did not reveal whether the router could use a known premise. Here the premise is hypothetical, never the actual contact label. For every background we stipulated **both** states and asked **both** rules, including both clause orders and both positions of the premise. The model was told to disregard the images. No call controlled a robot or contributed to a success rate.

```sh
d=experiments/shared/codex-030-benchmark-execution
python "$d/rule_controls.py" verify
python -m unittest discover -s "$d" -p 'test_rule*.py'
# Portable, no simulator or stored views required:
python scripts/vla_diag_rulecheck.py questions
```

| Upper and background | Correct replies | All four cells correct | Rule reversed: changed / both right¹ | Premise reversed: changed / both right¹ | Positive / negative clause first | Premise first / last |
|---|---:|---:|---:|---:|---:|---:|
| [2B](rules_2b.json), gray (primary) | 15/16 | 3/4 | 7/8 ; 7/8 | 7/8 ; 7/8 | 7/8 ; 8/8 | 8/8 ; 7/8 |
| [8B](rules_8b.json), gray (primary) | 16/16 | 4/4 | 8/8 ; 8/8 | 8/8 ; 8/8 | 8/8 ; 8/8 | 8/8 ; 8/8 |
| 2B, seven distinct stored image pairs | 85/112 | 1/28 | 29/56 ; 29/56 | 29/56 ; 29/56 | 42/56 ; 43/56 | 43/56 ; 42/56 |
| 8B, seven distinct stored image pairs | 112/112 | 28/28 | 56/56 ; 56/56 | 56/56 ; 56/56 | 56/56 ; 56/56 | 56/56 ; 56/56 |

¹ Two separate fractions over the same pairs, not conditional on a change. The last two columns are item counts. No invalid outputs. Both models reproduced all 24 original control inputs and replies on their respective versions. The eight prior grip sites have only seven distinct image pairs. The 112 items repeat 16 prompts over seven backgrounds; they are not 112 independent scenes. The private audit checked image hashes and the shared packets. Only gray packets can be regenerated without those images.

**What the control separates.** 8B was perfect at applying the stated hypothetical condition but did not change its choice in any of the six earlier real-state comparisons. Treating that as evidence of an inability to follow *any* conditional instruction would be misleading. It does not follow that vision was the only problem: the premise, instructions and information available differ, and a single frame need not identify the three-frame event. For 2B, a post-hoc inspection localized all 27 errors on stored images and its one gray error to the same cell: *assume not gripping; if gripping choose PLATE, otherwise STOVE*. It chose PLATE instead. This motivates reporting complete four-cell blocks, not just average item accuracy. These controls do not revisit the decision to keep the physical study on the development track.

### Does a three-frame display help the router respond to a changed grip? (08d)

[Try the paired scoring API](../../../docs/vla_diag_quickstart.md#optional-control-do-the-two-preceding-frames-change-a-grip-decision) · [2B receipts](history_2b.json) · [8B receipts](history_8b.json)

**Neither router got all four decisions right on any changed-state start.** Replacing three copies of the current image with three consecutive frames changed one of the 2B router's 24 real-scene answers and none of the 8B router's. The single 2B change corrected a decision for one rule, but the inverted rule still failed on that start.

```sh
d=experiments/shared/codex-030-benchmark-execution
python "$d/history_probe.py" verify
python -m unittest discover -s "$d" -p test_history.py
```

The unit behind the first two columns is one clean/slip pair whose three-tick grip label changed. Each such start contributes two rules. The last column includes both states of **all four** starts. Counts separated by a semicolon are changes and pairs with both answers correct, respectively; they use the same denominator.

| Router / input | All four routes correct | Direct grip readout: both correct | Same rule across states: changed ; correct | Same image across rules: changed ; correct |
|---|---:|---:|---:|---:|
| 2B / repeat tick 70 | 0/3 | 0/3 | 0/6 ; 0/6 | 0/8 ; 0/8 |
| 2B / ticks 68–70 | 0/3 | 0/3 | 1/6 ; 1/6 | 1/8 ; 1/8 |
| 8B / repeat tick 70 | 0/3 | 0/3 | 0/6 ; 0/6 | 8/8 ; 3/8 |
| 8B / ticks 68–70 | 0/3 | 0/3 | 0/6 ; 0/6 | 8/8 ; 3/8 |

- For both models all three changed-state starts failed the four-answer test in **both** conditions (no gain or loss). Neither passed the separate stable-state start. There were no invalid answers. The 8B router gave the same three answers on every real and gray panel: YES, PLATE if the positive clause named PLATE, STOVE otherwise. Both routers always answered YES to the new direct question, including on gray, despite reproducing the earlier NO answers on the original requests. Changing the wording and display together does not isolate which mattered.
- We replayed the same eight online action traces, not eight new rollouts. All matched the saved GPU and CPU event records, executed actions, handovers, terminal state and original decision images. Each view contained three 128×128 panels plus one gray tile. Both cameras differed between the two conditions at every site, and none of the three changed starts had identical clean/slip inputs. There were seven distinct image pairs per condition. Each upper reproduced 24 original controls, then answered 51 panel questions including three on gray (45 distinct inputs, no conflicting repeats). Public hashes permit checking the pairing, not reconstructing private images.
- This **post-hoc offline** check measures responses to a particular low-resolution display, not skill execution or video understanding. The contact masks were constant within each three-frame window. Earlier frames could provide visual context, but were not necessary to compute the label from an ideal contact sensor. Contact itself may be invisible in RGB. No formal Pace pairs were opened.

### Can a strict endpoint identify a correct routing decision? (08e)

**Not on a complete changed-grip quartet in this development panel.** For each of the three starts where grip changed, we crossed clean/slip with the two opposite rules. Of the resulting 12 questions, seven had a strict pass only with the requested skill, and five had none with either skill. Those five included at least one question at every start. Even a router choosing the requested skill every time could not have produced four strict passes at any of the three starts using these recorded branches.

```sh
d=experiments/shared/codex-030-benchmark-execution
python scripts/vla_diag_route_opportunities.py "$d/route_2b.json" --compare "$d/route_8b.json" --markdown
```

| Group | Only the requested skill passes on every question | All answers correct: 2B / 8B | All answers correct and all strict: 2B / 8B |
|---|---:|---:|---:|
| Primary spatial decision | 3/4 | 1/4 ; 0/4 | 0/4 ; 0/4 |
| Primary grip decision | 5/8 | 3/8 ; 3/8 | 3/8 ; 2/8 |
| Same view, opposite grip rules | 2/8 | 0/8 ; 3/8 | 0/8 ; 1/8 |
| Same rule, changed grip | 1/6 | 0/6 ; 0/6 | 0/6 ; 0/6 |
| Changed grip, all four decisions | 0/3 | 0/3 ; 0/3 | 0/3 ; 0/3 |
| Left/right and mirrored view, all four decisions | 3/4 | 0/4 ; 0/4 | 0/4 ; 0/4 |

Both routers answered all four questions correctly on **0/3** changed-grip starts. Their accuracy conditional on fully discriminating execution is **undefined**, not 0%. Spatial quartets differ: three starts could distinguish every decision, and neither router answered all four correctly there (0/3). The one unchanged-grip start is separate. The shared skill scores were identical across the two runs. Only the primary decisions controlled the robot; the other rows reuse the same branches. This is a post-hoc audit of **08b3**, not 08d, new trials or a new model gate. It does not establish that either destination is physically unreachable with a different expert, prefix or budget.

For a future panel, check both branches against the requested destination before relying on a terminal score to assess the router. Keep and report all prespecified starts. Separate the answer test from the subset where the expert makes every answer observable at the endpoint. [Definitions and JSON fields](../../../docs/vla_diag_quickstart.md#can-strict-outcomes-distinguish-the-two-decisions).
