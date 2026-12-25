# Codex 038: ASPIRE evidence gate for VLA-Diag RUA

## Decision

RoboRSIBench ASPIRE can be reused as the RUA **lifecycle and evidence
boundary**, not as VLA-Diag's scorer. The reusable pieces are:

- `Policy(BasePolicy)` plus the pinned `upstream/REVISION`;
- manual SAM3 and Contact-GraspNet service health evidence;
- `Playground -> submit/frozen skill manifest -> Exam` separation;
- explicit plan provenance and transfer dependencies; and
- separate `gateway` and `policy` model-usage accounting.

VLA-Diag continues to own observations, action admission, MuJoCo physics,
independent Check, strict/strict20/relaxed scoring, replay, and all
denominators. An ASPIRE package, plan, or usage receipt alone is never a
physical score and never enters the native VLA leaderboard.

## Evidence gate

The gate accepts a trusted `codex-036` pilot receipt only when the output
directory also contains:

```text
plan.json
model-usage.json
behavior/frozen-manifest.sha256
```

`plan.json` must expose `source` and `dependencies`. A transfer plan must have
at least one dependency. The usage file must pass the existing exact ledger
validator and equal the Exam trace ledger. The frozen manifest is parsed as a
sha256sum-style list; every Playground and Exam skill read must match it. Exam
cannot reset, revise, replay, write skills, or start from a different frozen
digest.

## Verification

```powershell
python -m unittest discover `
  -s experiments/shared/codex-038-rua-aspire-evidence `
  -p "test_*.py" -v

python experiments/shared/codex-038-rua-aspire-evidence/aspire_evidence.py --contract
```

When a real trusted Exam receipt and its artifacts are available, persist the
bundle as canonical JSON and verify it with:

```powershell
python experiments/shared/codex-038-rua-aspire-evidence/aspire_evidence.py `
  --verify path/to/aspire_evidence_receipt.json `
  --artifact-root path/to/scene-output
```

This experiment adds no physical trial by itself. A real RUA result still
requires the ASPIRE external worker IPC receipt, manual service-health
receipts, a non-sealed LIBERO task, a host-owned independent Check, and an
independent replay digest from `codex-036`.
