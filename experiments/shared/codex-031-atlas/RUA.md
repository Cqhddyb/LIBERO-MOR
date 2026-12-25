# Atlas RUA: an observation, a decision, an action receipt, a new observation

[Registry](../2026-12-25-codex-031-atlas.md) · [Exam subset](../../../scripts/vla_diag_atlas_rua.py) · [existing pose controller](../codex-022/bridge_v2.py)

For a program-like external RUA lifecycle, see [the ASPIRE-inspired Atlas
profile](RUA_ASPIRE.md) and its [CLI](../../../scripts/vla_diag_atlas_aspire.py).
It reuses the Playground/Exam boundary and independent declaration rule from
the RoboRSIBench ASPIRE adapter, but it is not official ASPIRE compatibility:
the worker emits only host-validated declarative actions and never receives a
simulator, scorer, receipt store or arbitrary-code executor.

**Scope.** AT09a is an independent implementation of a narrow, documented interaction pattern, not a port of ASPIRE or a binary-compatible RoboRSIBench host. It is for trusted evaluator code. Never hand an `Exam`, its callback, simulator, or interpreter to an untrusted policy. Give an isolated worker only copies of approved data; parse bounded structured answers on the host. The interface neither runs generated programs nor grants internet or model gateway access.

## Bring a policy: practice and exam on a fixed decision tree

The [AT09q host](../../../scripts/vla_diag_atlas_rua_tree.py) is a separate, data-only interface. It evaluates routing and completion reports, **not** motor control, arbitrary Python programs, or native ASPIRE. The pose API below is for online interaction, not the two-route replay host.

### Try it from a checkout

With Python 3.10+ and NumPy, from the repository root:

```sh
python scripts/vla_diag_atlas_rua_tree.py plan
python scripts/vla_diag_atlas_rua_tree.py self-test
python scripts/vla_diag_atlas_practice_card.py --check
```

`self-test` feeds blank views to an intentionally wrong constant policy. It exercises both phases but publishes no score. To try the real response ledger without a simulator, weights, or private images, export it to a **new** folder and run the same verifier:

```sh
python experiments/shared/codex-031-atlas/external_parity.py --export replay-example
python scripts/vla_diag_atlas_rua_tree.py verify --receipt replay-example/practice.json
python scripts/vla_diag_atlas_rua_tree.py verify --receipt replay-example/exam.json --frozen replay-example/practice.json --pin f4de6877785494ae879e629864f2f97b5b441338531e9cd569f99e13c5ce78d7
```

This imports six practice and 96 exam replies, checks all 64 note deliveries and recovers the same three-arm table for 48 cells. It does not replay the older five-condition comparison or the masking ablation as additional calls. The external host binds its own identity to the user-supplied policy digest. Its ledger pins therefore differ from the original benchmark exports even though prompts, observations and decisions agree.

### Connect a new stateless worker

1. **Local data.** On the trusted host, provide the private artifacts from `practice_views.py --run` and `experience_bank.py --run` with the locked AT09i control directory as `--source`. Each root contains `<control-digest>/before.npy` and `after.npy` with two RGB frames. Public Git includes only the digests. Missing frames or a changed pair are errors, never zero scores. `plan` and `self-test` do not require this data.
2. **Policy identity.** Compute a 64-character lowercase SHA-256 of your own immutable model, adapter and decoding manifest. Use the same digest in both phases. Run each command under a supervisor with a bidirectional pipe to a fresh, isolated worker. Do not connect one phase's conversation to the next. The host only exchanges data and cannot enforce process isolation on the supervisor's behalf.
3. **Transport.** For each line of host stdout parse `[stage, prompt, rgb]`. `rgb` is base64 encoding of raw, contiguous `uint8[2,256,256,3]`, front then wrist. Send one JSON line back on host stdin, e.g. `{"answer":"BASKET","output_tokens":3}`. Stage 1 requires PLATE or BASKET, naming the pudding's destination. Stage 3 requires DONE or FAILED. Only a valid route receives the corresponding terminal views. Unknown words are invalid decisions, not retries in the exam. Log to a separate stream. Responses are bounded to 4 KiB and 1–12 reported output tokens. This is not a billing gateway. Set an external timeout, do not give workers access to receipt files or labels, and reset conversation state for **each** independent prompt.
4. **Practice.** Use `python scripts/vla_diag_atlas_rua_tree.py practice --policy POLICY_SHA --views PRACTICE_ROOT --out NEW_PRACTICE_DIR`. Only failed practice attempts can be revised once. The host emits the canonical practice receipt digest on stderr; record it outside the exam directory **before** exam dispatch.
5. **Exam.** Use `python scripts/vla_diag_atlas_rua_tree.py exam --policy POLICY_SHA --views EXAM_ROOT --frozen NEW_PRACTICE_DIR/receipt.json --pin PRACTICE_DIGEST --out NEW_EXAM_DIR`. No-note, same-order and opposite-order arms get identical starts and revisions. The worker does not receive hidden geometry, case IDs or exam feedback. Read `arms` in `NEW_EXAM_DIR/receipt.json`. Verify as in the example above with your paths and pin.

This is a developer-facing protocol, not a tamper-proof submission system. Store the policy manifest, pin and logs independently. Verification reconstructs input identities and grading from the ledger; it cannot attest to the worker's weights, honesty about token usage, or absence of outside memory. Never count a new ledger as new physical trajectories.

## Inspect the results without a simulator

- [Practice and feedback card](practice_card.md): `python scripts/vla_diag_atlas_practice_card.py --check` audits revisions, note reads and a matched feedback-label ablation.
- [Online agent card](rua_card.md): `python scripts/vla_diag_atlas_rua_card.py --check` verifies 40 real interactions and 18 extra recovery controls.
- [Two-package decision card](experience_card.md): `python scripts/vla_diag_atlas_experience_card.py --check` verifies frozen demonstrations, mid-task language revisions and completion judgments. Use `--json` instead of `--check` for the structured export. These decisions reuse eight physical paths; never append them to the online denominator.

The commands check committed evidence and do not require model weights, simulator assets or GPU access. They cannot reproduce private action streams from their hashes.

## How to attach one decision

From the repository root run `python -m unittest discover -s experiments/shared/codex-031-atlas -p test_rua.py` (Python 3.10+, NumPy). The host builds `Exam(instruction, raw_observation, step, budget=280)`. `step` takes one normalized float32 OSC command and returns the next raw LIBERO observation. Use the following pattern in a trusted adapter:

```python
async def move_once(api, choose):
    keys = ['exam/frame', 'exam/step_budget', 'exam/instruction', 'view/arms',
            'sensor/agentview/rgb', 'sensor/eye_in_hand/rgb']
    if not set(keys) <= set(api.policy_available_keys):
        raise ValueError('inapplicable sensor profile')
    obs, ref = (await api.read(keys, capture_ref=True)).result
    target, ticks = await choose(obs)  # data-only IPC; no evaluator handle
    reply = await api.action(groups={'right_ee': {'action_type': 'pose', 'values': target}},
                             steps=ticks, decision_basis={'ref': ref, 'source': 'explicit'})
    receipt = (await api.request.status(reply.id)).result['receipt']
    assert receipt['executed_steps'] == ticks
    return (await api.read(keys, ref=reply.result['observation_ref'])).result
```

- Public streams are `[1,256,256,3]` uint8, rotated 180° once like the Atlas external adapter. Permission is checked before returning any element of a batch. A read reference fixes its field set. Forward only current, episode-local references. No exam seed, simulator state, object pose, truth, goal progress or reward is sent.
- Atlas offers one `right_ee` pose: absolute world metres, unit `qw qx qy qz`, opening 0 closed or 1 open. Readback is continuous, not a valid binary target by default. Intermediate targets are rejected. Both sensed and requested positions are translated by `(0,0,1)` m before 022 applies OSC feedback. The conversion reorders to `xyzw`, maps closed/open to `+1/-1` and executes 1–20 control ticks at 20 Hz. This is **not** a collision-checked IK path. The controller reaching the requested pose is not implied by a completed receipt.
- The host enforces a fixed budget and an explicit same-frame decision basis. Querying status cannot replay a command. A step callback can fail after moving; its confirmed prefix is a lower bound, `executed_steps` is unknown, further actions are forbidden. A declaration ends interaction but cannot confer success. Independent physical scoring and any post-stop holds belong to the evaluation runner.
- Missing: official socket protocol and `BasePolicy` runtime, retained historical frames, joint trajectories, navigation, calibrated RGB-D **inside the pose API**, planning services, code execution, external gateway billing and executable skill inheritance. AT09c publishes a separate calibrated observation profile; AT09n freezes text notes, not executable skills. Do not advertise native ASPIRE support. Its documented observation path needs camera calibration and depth; SAM3 and Contact-GraspNet need separately provisioned services. Treat a richer sensor/tool profile as a **separate track**, not the VLA input-matched table.

## Original protocol sketch and remaining comparisons

First establish that two different tools can change the outcome at an identical decision prefix. Report available opportunities and both-branches-fail separately. Compare a real multi-turn policy to the same policy without feedback and to forced alternatives. Count primary trajectories once. Charge separate action, wall, blocked, inference/tool and practice budgets. Compare physical `strict` first, then `done AND strict`, false completion, missed completion, successful retries and harmless versus disruptive contact. Do not convert an unobserved opportunity to an error.

AT09j below tests supplied, frozen demonstrations. For a later autonomous practice experiment, freeze a new disjoint Atlas development split before practice. On the **same** evaluation tasks and starts compare (1) no practice, (2) same-task practice on other starts, (3) prerequisite-only practice, e.g. two one-object transfers before a dual assignment. Do not allow examination-time writes, reset, or other seeds' histories; pin and verify manifests of skills, logged reads and actual calls. Report training exposure separately: no agent practice is not proof that pretraining omitted the task. This proposal does not authorize any historical sealed task.

## Source mapping

RoboEvolve documentation reviewed 2026-12-25: [ASPIRE adaptation](https://scalelab-evolve.github.io/docs/zh/docs/roborsibench/policy-library/aspire/), [experience protocols](https://scalelab-evolve.github.io/docs/zh/docs/roborsibench/protocols/), [policy lifecycle](https://scalelab-evolve.github.io/docs/zh/docs/roborsibench/api-policy/), [read](https://scalelab-evolve.github.io/docs/zh/docs/roborsibench/api-read/), [action](https://scalelab-evolve.github.io/docs/zh/docs/roborsibench/api-action/), [receipts](https://scalelab-evolve.github.io/docs/zh/docs/roborsibench/api-runtime/). The documented adapter baseline `fb72245` and NVlabs reference `fa00f0e` identify the source of the design, not locally tested dependencies.

## AT09b: positive control on physical execution, **not an agent score**

```sh
d=experiments/shared/codex-031-atlas
python "$d/pose_controls.py" --verify "$d/pose_controls.json"
```

The [receipt](pose_controls.json) contains 20 distinct action and state digests for the 20 AT08g cells. At handover the evaluator used privileged geometry once to construct a pose program. No image, language model, human placement or state edit drove the motion. Each program sent 14 pose requests to the interface and physically executed 280 ticks. A new CPU process replayed the commands for each cell. The public check recounts the receipts; rebuilding the physical evidence requires the pinned host and simulator assets, and `--run NEW_PRIVATE_DIRECTORY` instead of `--verify`.

| Measurement | Result |
|---|---:|
| Verified pose receipts / separate episode replays | 280 / 20 |
| Stable grasp → lift ≥30 mm → carry ≥100 mm → release | 20/20 |
| Final strict, direct receiver support and subsequent strict20 | 20/20 each |
| Either finger on an unrelated body for three consecutive ticks | 0/20 |
| Matched pairs with identical actions and states through tick 140 | 10/10 |
| Both destinations achievable, wrong destination excluded | 10/10 pairs |

The two branches pick up the same box and then diverge. Under **this controller**, choosing the destination can change the result. This rules out physical impossibility for these specific transfers. It does not show that a nonprivileged worker can estimate object poses, select the tool or recover from a disturbance. Do not append these runs to a model table or count them as independent new scenes.

## AT09c: public-channel fixtures for the enhanced tool track

`python experiments/shared/codex-031-atlas/calibrated_views.py --verify experiments/shared/codex-031-atlas/calibrated_views.json` recounts five handovers and ten [paired observations](calibrated_views.json). Each camera was sampled twice without stepping. The separate [sensor publisher](../../../scripts/vla_diag_atlas_rgbd.py) exports uint8 color, float32 axial depth in metres, pinhole intrinsics, optical-to-world transform, and measured robot pose/fingers. Pixel centres start at `(0,0)` top left. Never pass object states, IDs or masks. The Mesa version uses only visual geometry and a verified llvmpipe software device. It is **not** the original two-RGB GPU profile. A tiny projection round-trip residual tests arithmetic, not the accuracy of any predicted object centre. Only start 1 was made available for visual-tool development; these are still development scenes, not a new blind split.

## AT09d: isolate a tool-frame error before attributing errors to an agent

```sh
d=experiments/shared/codex-031-atlas
python "$d/visual_controls.py" --verify "$d/visual_controls.json"
python "$d/jaw_controls.py" --verify "$d/jaw_controls.json"
```

The [vision worker](../../../scripts/vla_diag_atlas_table_tool.py) receives only public arrays. It uses a tabletop mode, metric size and color priors specific to two packages, a plate and a basket. It does not infer which object the user requested. The [first run](visual_controls.json) incorrectly assumed that the jaws move along wrist-local X. Mount and finger rotations cancel, so the actual slide axis is Y. The [correction](jaw_controls.py) uses the static robot description and measured wrist orientation. It keeps the same five detector outputs, arm position setpoints, opening commands and times, changing only commanded rotation. The first version is retained deliberately for reproduction. Use the corrected transform for new callers.

| Forced visual tools, same 20 cells | Bilateral | Lift | Carry | Strict | Discriminating forks |
|---|---:|---:|---:|---:|---:|
| Wrong jaw transform | 20 | 8 | 2 | 0 | 0/10 |
| [Corrected transform](jaw_controls.json) | 20 | 20 | 20 | 20 | 10/10 |

All 40 trajectories passed independent replay. After correction, 4/4 development-start and 16/16 remaining-start requests reached strict success. This isolates an interface fault in this tool, not in SmolVLA. Neither row is an autonomous agent score. The inputs are richer than the RGB policy profile; the tasks share five initial states and are not 20 independent scenes.

## AT09t/e: real local worker with a frozen four-stage tool menu

To verify the public summaries without weights, a GPU or a policy account:

```sh
d=experiments/shared/codex-031-atlas
python "$d/agent_worker.py" --verify "$d/worker_check.json"
python "$d/live_agent.py" --verify "$d/live_agent.json"
```

**What the agent sees.** [Wire format](agent_protocol.py) and [host](agent_session.py). A policy receives one JSON line with `meta` and `rgb`. `rgb` is base64 for two consecutive 256x256x3 uint8 views, front then wrist, top-left origin. Meta contains only the stage, original instruction, current user update (null on the first turn), requested tool words, and measured gripper opening. No simulation handle, scores, package poses, fault signal or proof-of-success flag. The fixed visual skill uses the richer calibrated RGB-D profile at handover. The language worker does not get those depth maps. The local process boundary is for a trusted implementation; it is not a security sandbox for arbitrary code.

| Tick | Decision based on current evidence | Consequence |
|---:|---|---|
| 0 | `PUDDING` / `CHEESE` | Select one of two frozen visual picks, ending after lift. |
| 140 | `PLATE` / `BASKET` | User asks to keep the destination or switch to the other one. Attempt transport and release. |
| 240 | `RETRY` / `RETRACT` | Repeat opening before retreat, or retreat with the last executed gripper command. No ground-truth fix. |
| 280 | `DONE` / `FAILED` | No further motion. Report self-assessment separately from physics. |

To test another trusted decision function, implement `call(packet: bytes) -> dict`, decode with `agent_protocol.unpack`, then return the fields validated in `agent_protocol.check`: `query` (SHA-256 of the unchanged packet), `response` (digest of output tokens and text), `choice`, `tokens`, and synchronized `ms`. Only the exact word after case and whitespace normalization is accepted; otherwise return `INVALID`. Use `agent_session.Decisions(call)` with an independent worker and a new model/runtime manifest. The registered runner is intentionally pinned to the tested model; do not replace weights behind its identity. There is no free-form generated code, billing gateway, practice coordinator or online skill update here.

**Audit semantics.** The [host](live_agent.py) checks all 14 action receipts per trial. The fault branch replaces only actual opening commands at ticks 221–240 with a closed command. Report the request, actual effect, bilateral target contact at 240, retry, and final result separately. A retry followed by success alone does not prove it was necessary. The last declaration is outside the 14 s simulation horizon. Cache hits are not new model calls. Primary wall time includes sensing, controls and inference but excludes reset, model load, warmup and replay. Do not interpret these lockstep clocks as an online pace score. A separate CPU process steps the saved executed commands, verifies state hashes, contacts, events and terminal windows and checks stored request bytes against replayed opening and history; it does not regenerate images or decisions. The public verifier recounts summaries, not private trajectories.

**[Development receipt](live_agent.json), one start.** Qwen3-VL-2B-Instruct chose the requested package in 8/8 cells (two distinct requests) and the correct updated destination in 6/8 (three of four distinct requests). Strict success was 3/4 normally and 0/4 under interrupted release. All four interrupted trials had bilateral target contact at tick 240: two `RETRACT`, two `INVALID`, zero `RETRY`. All eight final replies were `DONE`, including five physical failures. One normal `INVALID` at 240 was followed by physical success without motion to a new setpoint. Two kinds of error can therefore be measured separately: violation of the output contract and a false declaration. This is not a claim about a general inability to recover, or a trained-versus-architectural diagnosis.

## AT09f/g/h: five-start diagnostic card and matched release controls

[Read the card](rua_card.md) · [JSON](rua_card.json) · [Recount CLI](../../../scripts/vla_diag_atlas_rua_card.py) · [Development input](live_agent.json) · [Other starts](layouts_agent.json) · [Forced branches, development](release_dev.json) · [Forced branches, other starts](release_rest.json)

From the repository root, with Python 3.10 and NumPy, run:

```sh
python scripts/vla_diag_atlas_rua_card.py --check
python scripts/vla_diag_atlas_rua_card.py
python scripts/vla_diag_atlas_rua_card.py --json
```

The first command recomputes canonical summaries and compares both committed outputs. It needs no GPU, simulator, model files or network. It is a **receipt recount**, not a new physical replay. The 40 primary trajectories and 18 new forced alternatives were each replayed in separate CPU processes during the run. The unpublished inputs include images and executed commands. These cannot be recovered from the public hashes.

### What the paired experiment distinguishes

* **Updating a plan vs. selecting a fixed destination.** On 10 distinct KEEP requests the policy selected the right receiver 10 times. SWITCH was correct on 5/10, but the post-hoc required-vs-chosen table shows that it always selected the basket. The physical fault happens later; counting each sibling as another independent answer would double the apparent sample size.
* **Execution error vs. missed recovery.** In the 20 interrupted episodes, the requested target remained between the fingers at tick 240. Five had already routed to a wrong receiver. In the other 15, both choices were correct and the nominal counterpart no longer held the object. The evaluator reconstructed the same 240-tick actions and states and compared two 40-tick suffixes. Opening again before retreat succeeded in 15/15, retreat alone in 0/15. On these same opportunities the agent had issued 12 legal retreats and 3 invalid replies. Reuse the observed arm, if any. Never add a forced success to the agent's score.
* **Declaring vs. completing.** The agent declared DONE in 40/40. Only 15 were strictly successful. Report 25/40 false among declarations and 25/25 false among physical failures separately. Neither metric estimates reliability on other scenes.

The menu, image profile, prompt, hardware layer, selected object categories and development layouts define the scope. We cannot infer whether training coverage, model architecture, the interface vocabulary or vision caused the failure. A direct test of visual/proprioceptive dependence needs an independently registered input intervention. A test of experience transfer additionally needs disjoint practice/exam seeds and a frozen, traceable skill library. The two comparisons must not be conflated with this fixed-tool baseline.

## AT09i · Can the visual skills be composed?

Run `python experiments/shared/codex-031-atlas/visual_composition.py --verify experiments/shared/codex-031-atlas/visual_composition.json` from the repository root. The [ten controls](visual_composition.json) used the five frozen RGB-D predictions from AT09d-r1. No simulator pose entered either skill planner. The host chose which tools to run, so **none of these is an agent success**.

Both arrangements of the two packages passed the two-transfer physical witness in all five layouts (one tool-development layout and four others). Each pair began with identical actions and states for 140 ticks. Each first transfer matched all 280 ticks of its earlier atomic counterpart. Without resetting, both objects met their respective grasp, lift and transport gates and the two placements survived the terminal checks. All ten independent CPU action replays matched. This establishes a decision point with two feasible continuations, not general visual competence or knowledge transfer.

## AT09j · Frozen demonstrations and instruction revisions

```sh
d=experiments/shared/codex-031-atlas
python "$d/experience_bank.py" --verify "$d/experience_bank.json"
python "$d/experience_exam.py" --verify "$d/experience_exam.json"
```

[Observation and lesson registry](experience_bank.json) · [Decision receipts](experience_exam.json). Inspired by RoboRSIBench's separation of experience sources, **not** an official protocol run. The comparison uses supplied text demonstrations of previously executed public visual tools, not an agent writing or training its own skills. The demonstration was fixed by the original order *before* any update; it contains no evaluation score. A single dual demonstration (560 control ticks) and two isolated prerequisites (280 each) came from layout 1. No demonstration was taken from an exam path. Layouts 0, 2, 3 and 4 each contribute two initial orders crossed with KEEP or SWAP. These are related development examples, not a test of pretraining exposure.

After the common pick the host issues the update, then the worker chooses the route for **both** packages. It sees the front and wrist images at tick 140; only the chosen branch's final images are sent for a separate completion declaration. The host reads the chosen branch's two physical placements against the **updated** order, not its original positive-control label. The two continuations per layout are previously executed and independently verified; there are eight physical paths, **not** 48 new rollouts. Only inference was repeated under changed conditions.

| Experience source | KEEP | SWAP | Both correct for the same original order | Correct overall | False DONE / wrong |
|---|---:|---:|---:|---:|---:|
| None | 8/8 | 0/8 | 0/8 | 8/16 | 8/8 |
| One dual demonstration | 8/8 | 0/8 | 0/8 | 8/16 | 8/8 |
| Two single demonstrations | 8/8 | 0/8 | 0/8 | 8/16 | 8/8 |

Qwen3-VL-2B-Instruct made 96 distinct decisions on CPU BF16 (two unscored warmups and four synthetic gate calls excluded). No invalid or cached exam responses. In each arm it selected each route eight times and always acted on the **original** allocation. It declared DONE on every terminal view. Neither demonstration arm changed the correctness of any matched decision. This identifies a behavioral failure to implement this wording of the revision and a completion-reporting problem. It does not separate ignoring the update from misunderstanding the relational instruction, prove that training cannot help, or measure execution throughput.

## AT09k · Does the form of the revision matter?

`python experiments/shared/codex-031-atlas/explicit_update.py --verify experiments/shared/codex-031-atlas/explicit_update.json` checks the [32 new decisions](explicit_update.json) and the 16 reused no-demonstration cells. This exploratory contrast was registered after observing AT09j. It changes only the update sentence and compares two semantically equivalent orders of explicit destination assignments. Same model, CPU profile, prior orders, views, action options and scoring.

| Revision | KEEP | SWAP | Requested basket for pudding on SWAP | Said DONE on SWAP | SWAP correct and declared DONE |
|---|---:|---:|---:|---:|---:|
| Relative (reused) | 8/8 | 0/8 | 4/8 | 8/8 | 0/8 |
| Explicit, pudding first | 8/8 | 6/8 | 6/8 | 5/8 | 5/8 |
| Explicit, cream cheese first | 8/8 | 4/8 | 8/8 | 0/8 | 0/8 |

The two explicit orders agreed on 14/16 route choices. The cream-cheese-first revision elicited **BASKET and FAILED every time destinations changed**, even on the four successful branches. Its zero false-DONE count does not mean it can recognize success. The no-demo worker can implement some explicit corrections, contradicting a blanket claim that it never uses updates. These probes cannot determine whether the cause is training, architecture or prompting. No inference about the official ASPIRE policy follows.

## AT09m–r · Does a failed attempt help on another layout?

[Practice card](practice_card.md) · [Observation split](practice_views.json) · [Practice logs](rua_practice.json) · [Frozen-history exam](note_exam.json) · [Outcome-label ablation](mask_feedback.json).

The program chooses between exactly two verified continuations. It is **not** writing code. During practice, the 2B worker receives one binary result on failure and may revise once. Each valid route costs 560 equivalent steps including the replayed prefix. The host formats two immutable notes from all attempts, including mistakes. No human correction or answer key is inserted. The first route, retries and all charges are independently recounted. Practice took six calls and used both continuations of layout 1. Neither retry changed the original choice.

The exam uses layouts 0, 2, 3 and 4. It assigns a version based only on the initial order. A different process gets the note text, never the order index, trace ID, check result or a mutable store. Both KEEP and SWAP use the entire same note. Only the selected physical branch supplies terminal images. All reads commit the version ID, prompt hash and input digest. Delivery alone cannot establish that the policy made use of the content.

Compared with the shared no-note baseline, same-order notes corrected three of eight swaps, all toward the basket. Opposite-order notes did not change any choice. Replacing just `PASS` and `FAIL` with `----` erased all three changes. Attempt counts and text length in characters stayed fixed; tokenization need not be identical. Every wrong branch still elicited DONE. The label contrast is exploratory and one-directional, with related layouts in one scene. This does not establish learning a general swap rule, general-purpose skill transfer, training exposure or architectural cause.
