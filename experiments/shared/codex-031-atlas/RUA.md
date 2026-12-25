# Atlas RUA: an observation, a decision, an action receipt, a new observation

[Registry](../2026-12-25-codex-031-atlas.md) · [Exam subset](../../../scripts/vla_diag_atlas_rua.py) · [existing pose controller](../codex-022/bridge_v2.py)

**Scope.** AT09a is an independent implementation of a narrow, documented interaction pattern, not a port of ASPIRE or a binary-compatible RoboRSIBench host. It is for trusted evaluator code. Never hand an `Exam`, its callback, simulator, or interpreter to an untrusted policy. Give an isolated worker only copies of approved data; parse bounded structured answers on the host. The interface neither runs generated programs nor grants internet or model gateway access.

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
- Missing: official socket protocol and `BasePolicy` runtime, retained historical frames, joint trajectories, navigation, calibrated RGB-D, planning services, code execution, external gateway billing and persistent skills. Do not advertise native ASPIRE support. Its documented observation path needs camera calibration and depth; SAM3 and Contact-GraspNet need separately provisioned services. Treat a richer sensor/tool profile as a **separate track**, not the VLA input-matched table.

## Proposed comparison, not an executed result

First establish that two different tools can change the outcome at an identical decision prefix. Report available opportunities and both-branches-fail separately. Compare a real multi-turn policy to the same policy without feedback and to forced alternatives. Count primary trajectories once. Charge separate action, wall, blocked, inference/tool and practice budgets. Compare physical `strict` first, then `done AND strict`, false completion, missed completion, successful retries and harmless versus disruptive contact. Do not convert an unobserved opportunity to an error.

For a later experience experiment, freeze a new disjoint Atlas development split before practice. On the **same** evaluation tasks and starts compare (1) no practice, (2) same-task practice on other starts, (3) prerequisite-only practice, e.g. two one-object transfers before a dual assignment. Do not allow examination-time writes, reset, or other seeds' histories; pin and verify manifests of skills, logged reads and actual calls. Report training exposure separately: no agent practice is not proof that pretraining omitted the task. This proposal does not authorize any historical sealed task.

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
