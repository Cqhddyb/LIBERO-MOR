# Codex 082 · RoboRSIBench/ASPIRE operational bridge

## Decision

**Yes, we can and should use the RoboRSIBench ASPIRE interface for the RUA
suite, but as an execution front-end rather than as VLA-Diag's scorer.** The
mature part we reuse is the policy lifecycle and evidence boundary:

```text
RoboRSIBench plan -> run -> inspect
```

The ASPIRE policy enters through `policy.py:Policy(BasePolicy)`, keeps its
upstream/runtime/prompts/ports in a policy bundle (including its service scripts), and starts SAM3 and
Contact-GraspNet as host services. These properties make it a substantially
better RUA harness than the previous placeholder worker bridge.

## What stays owned by VLA-Diag

RoboRSIBench's declaration, `done()`, official score, skill/frozen-manifest
status and model-usage accounting are **evidence only**. VLA-Diag still owns:

- hidden perturbation injection and its hash receipt;
- trajectory, contact and physical-state checking;
- strict / strict20 / relaxed / weak success;
- real-clock, simulation-clock, action age and queue timing;
- independent CPU/no-render replay;
- the final denominator and Diagnostic Card.

This separation is important because ASPIRE is a worker/programming agent loop,
not a conventional `policy(obs) -> action` API. We must not call its `done()`
result a VLA-Diag success result.

## Condition admission

The bridge emits an explicit support matrix. The first executable pilot should
be:

```text
Transfer, Exam, supermarket B1, seeds 0/1 (documented A1/A2 ancestors):
  clean + vision_occlusion
```

`vision_occlusion` is admitted only with a host observation wrapper and a
condition receipt. Codex 083/087 now also has tested host seams for deterministic
RGB noise/brightness/compression, explicit language variants, joint-state noise,
zero-fill proprioception, action noise/dropout, action delay and stale-action
output. These are still only **host-executable capability rows** until a real
ASPIRE run, independent physical checker and CPU/no-render replay exist.

The following remain registered but deliberately blocked until the matching
renderer/world/exposure gate exists:

- motion/defocus blur, shadow/splash and camera pose/shake changes;
- end-effector pose noise;
- world dynamics, distractors and mid-episode environment intervention;
- unseen-object OOD and early gripper release.

The bridge is intentionally fail-closed: a condition that is merely named in
the registry is not automatically executable, and `bridge_registered` never
means that a physical score has been admitted.

## Receipt and execution sequence

The documented policy tree is first checked by
`codex-086-rua-roborsibench-aspire-docs-conformance`.  This is a mandatory
input to the bridge; it verifies the `services/` scripts and the documented
`plan.json` + `report.json` evidence pair without importing the policy.

With a trusted private `policy/aspire` bundle containing `policy.py`, `upstream/`, `aspire_runtime/`, `prompts/`, `services/`, and `ports.json`:

1. Run Codex 049 static policy preflight and Codex 086 documentation
   conformance; do not import or execute `policy.py` during either gate.
2. Start SAM3 and Contact-GraspNet on the ports in the same `ports.json`, then
   save an independent service-health receipt.
3. Run the official `roborsibench plan`, `run`, and `inspect` lifecycle; for
   Direct/Transfer Exam rows, `plan.json` and `report.json` are required.
4. Keep the host perturbation hidden from the policy and save a condition
   receipt containing `condition_id`, `seed`, `paired_clean_id`, and the hidden
   flag.
5. Run `aspire_episode_bridge.py` to hash the official evidence plus the five
   VLA-Diag artifacts.
6. Only after the bridge is ready, run the independent physical checker and
   CPU/no-render replay. Official declarations never replace those labels.

No physical RUA trial is claimed by this commit; the private policy bundle is
still required. The bridge only makes the next real run reproducible and
fail-closed.

## Generate the support matrix

```powershell
python experiments/shared/codex-082-rua-roborsibench-aspire-operational-bridge/aspire_episode_bridge.py `
  --support-matrix artifacts/rua/codex-082/aspire_condition_support_matrix_v1.json
```

## Verify

```powershell
python -m unittest discover `
  -s experiments/shared/codex-082-rua-roborsibench-aspire-operational-bridge `
  -p "test_*.py" -v
```


