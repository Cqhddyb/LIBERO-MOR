# AT11: external RoboRSIBench ASPIRE policy adapter

This directory is the VLA-Diag ingestion and receipt gate for an external
RoboRSIBench ASPIRE policy tree. It is not an ASPIRE implementation, does not
start SAM3 or Contact-GraspNet, and does not produce a physical score.

The adapter accepts the public policy shape documented by RoboRSIBench:
`policy.py` with `Policy(BasePolicy)`, the pinned `upstream/` checkout,
`aspire_runtime/`, role prompts and `ports.json`. It binds that package to a
VLA-Diag host contract with:

- atomic `policy_available_keys` reads;
- host-owned bounded actions and actual executed-step receipts;
- Playground-only reset/submit/finish lifecycle operations;
- Exam single-attempt declarations;
- separate gateway/policy model-call ledgers;
- independent Check as the only source of autonomous success;
- explicit exclusion from the native VLA leaderboard.

## No-score package gate

```powershell
python experiments/shared/codex-033-rua-aspire/aspire_external.py --plan
python experiments/shared/codex-033-rua-aspire/aspire_external.py --self-test
python -m unittest discover -s experiments/shared/codex-033-rua-aspire -p "test_*.py" -v
```

For a real policy tree, the package must be inspected before the manifest is
created. The evaluator never starts the third-party services:

```powershell
python experiments/shared/codex-033-rua-aspire/aspire_external.py `
  --manifest `
  --policy C:\path\to\policy\aspire `
  --requested-key exam/instruction `
  --requested-key exam/frame `
  --requested-key view/front/rgb `
  --available-key exam/instruction `
  --available-key exam/frame `
  --out experiments/shared/codex-033-rua-aspire/aspire_manifest.json
```

The manifest gate is still compatibility evidence, not RUA capability. A real
worker must pass the separate IPC gate and then a trusted-host physical pilot.
The resulting RUA card will report strict/strict20, tolerant progress,
intervention recovery, real-clock wait, Pace, model/service usage and all
independent replay hashes in a separate RUA table.

## Documented ASPIRE surface covered by this adapter

The adapter now audits the public RoboRSIBench surface needed by a real
`Policy(BasePolicy)` worker:

- atomic `api.read` permission decisions and observation references;
- `api.robot.plan_ee`, `api.robot.plan_motion`, `api.navigation.map`, and
  `api.robot.get_state` as host-owned, no-hidden-state receipts;
- `api.action` and `api.robot.move_joints` with requested/admitted/executed/
  charged step arithmetic;
- `api.policy.record` and `api.request.status` as non-scoring audit events;
- Playground-only reset/submit/finish and Exam single-attempt declarations,
  including `seed_mode`, `generation`, `reason`, and `declaration_source`;
- `api.model.open`/`coding`/`call`/`responses` versus policy-side
  `api.model.request`/`begin`/`report` ledgers with unique call IDs.

This is an interface adapter, not a native ASPIRE runtime. The benchmark host
still owns the LIBERO observation snapshot, action admission, physical Check,
strict/strict20 scoring, replay, and denominator. ASPIRE's BEHAVIOR-1K scene
bank, official scores, third-party service processes, and arbitrary generated
program execution are not imported into the native VLA table.

The documented service policy remains manual and external: the evaluator may
verify `ports.json` and record health evidence, but it does not start or mutate
SAM3 or Contact-GraspNet. A package gate or IPC handshake alone never produces
a RUA capability score.
