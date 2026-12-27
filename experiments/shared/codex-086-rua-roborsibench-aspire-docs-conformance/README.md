# Codex 086 · RoboRSIBench/ASPIRE documentation conformance gate

## Decision

The RoboRSIBench ASPIRE policy-library interface is usable for the RUA suite,
but only as the **execution front-end**. This experiment makes the public
integration contract explicit and hashable before any real physical run:

- `policy.py` exports `Policy(BasePolicy)`;
- the pinned ASPIRE upstream checkout is `fa00f0ef2bc1d91d594b9aa502c22133c9f538f7`;
- `upstream/`, `aspire_runtime/`, `prompts/`, `services/`, and `ports.json` are
  present in the policy bundle;
- `services/bootstrap.sh`, `services/start.sh`, and `services/check.py` are
  present, but the evaluator does **not** start them;
- SAM3 and Contact-GraspNet use the same `ports.json`, and an independent
  service-health receipt is mandatory;
- the documented `plan -> run -> inspect` lifecycle is emitted as shell-free
  commands;
- the documented `report.json` is inventoried as evidence only. Its score and
  `done()`/`submit()` declarations never become a VLA-Diag label.

The gate is static: it never imports `policy.py`, starts a service, calls the
RoboRSIBench CLI, or creates a physical trial.

## Run

```powershell
python experiments/shared/codex-086-rua-roborsibench-aspire-docs-conformance/roborsibench_aspire_docs_conformance.py `
  --policy-root path/to/policy/aspire `
  --protocol transfer --phase exam --scene supermarket --target B1 `
  --run-output path/to/runs/aspire-b1 `
  --output artifacts/rua/codex-086/aspire_docs_conformance.json
```

The first real pilot remains:

```text
Transfer / Exam / supermarket / B1 / seeds 0,1
clean + vision_occlusion
```

After this gate passes, the required order is:

```text
Codex 049 preflight
→ external SAM3 + Contact-GraspNet health receipt
→ RoboRSIBench plan/run/inspect
→ Codex 083 hidden host condition receipt
→ Codex 082 score-free evidence bridge
→ independent VLA-Diag checker
→ CPU/no-render replay
```

No physical RUA result is claimed by this commit; the private RoboRSIBench
policy bundle is still required.

## Verify

```powershell
python -m unittest discover `
  -s experiments/shared/codex-086-rua-roborsibench-aspire-docs-conformance `
  -p "test_*.py" -v
```
