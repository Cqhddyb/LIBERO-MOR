# Codex 078 · refresh the multisuite registry with canonical ASPIRE scope

This follow-up makes the repository-wide multisuite registry consume the
canonical RoboRSIBench/ASPIRE plan from Codex 077 instead of the old one-task
tri-protocol smoke matrix.

The registry now records:

- 30 RoboRSIBench/ASPIRE tasks across supermarket, kitchen and lab;
- Zero-shot 30 tasks, Direct 30 tasks and Transfer 15 tasks;
- 150 planned Exam rows for two matched seeds (60/60/30);
- `protocol_planned_bundle_blocked` and zero score-eligible ASPIRE tasks until
  a real `policy/aspire` bundle passes Codex 049;
- the pilot condition catalog remains separate from the Exam count.

This is a scope/provenance refresh only.  It does not run a worker, import the
RoboRSIBench score, modify the frozen LIBERO denominator, or touch sealed
`libero_object` tasks 7–9.

## Verification

```powershell
python -m unittest discover `
  -s experiments/shared/codex-076-multisuite-benchmark-registry `
  -p "test_*.py" -v
```
