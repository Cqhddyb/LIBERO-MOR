# Codex 074 · RoboTwin diverse-10 scene and observation smoke

This is the first executed task-extension smoke after the score-free RoboTwin
inventory/adapter work. It uses the audited first-wave registry in
`configs/robotwin_diverse_10.yaml` from the AURA-Coupling environment on
`5090-15`.

## Scope

The run initializes each scene with seed 0 and checks that the environment
provides:

- three nonblank RGB observations (`head_camera`, `left_camera`, `right_camera`)
  with shape `240 x 320 x 3`;
- a finite 14-DoF joint state;
- a valid exclusive GPU admission and render PCI provenance.

It **does not** run a policy, compute task success, attach an independent
checker, or create a VLA-Diag model score. The receipt therefore remains
score-free.

## Result

```text
10 registered tasks
9 scene/observation initializations passed
1 initialization failed: put_bottles_dustbin
```

The failed task is retained as a negative admission result. Its error is:

```text
AttributeError: 'Robot' object has no attribute 'left_planner'
```

The remote log also reports missing optional `curobo` and `pytorch3d` imports
while constructing the planner. We do not silently drop the task or relabel it
as a pass. The 9 passing tasks are only **scene/observation-admitted**; they are
not policy-success results.

## Evidence

- `remote_smoke.log`: full remote preflight and run log;
- `remote_smoke_receipt.json`: extracted ten-row smoke receipt;
- `provenance_receipt.json`: source hashes, environment versions and score
  boundary;
- `audit_scene_smoke.py`: fail-closed local audit;
- `contract.json`: extension admission contract.

Run the audit:

```powershell
python experiments/shared/codex-074-robotwin-diverse-10-smoke/audit_scene_smoke.py `
  experiments/shared/codex-074-robotwin-diverse-10-smoke/remote_smoke_receipt.json `
  --log-sha256 07450c8122c04f8cd8560e15e175baef7e2a07a9fb97c18e47ba11f109838b74 `
  --manifest-sha256 cd383b166222000dc40ad096771c1a7aeb91b4e3f9db4c7b09a8096d99d4aa4e `
  --out artifacts/rua/codex-074/scene_smoke_audit.json
```

The next step is to fix or explicitly exclude the missing planner dependency,
then attach the policy trace and independent checker before admitting this task
into the multi-angle Diagnostic Card.
