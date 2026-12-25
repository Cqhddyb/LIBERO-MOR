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
