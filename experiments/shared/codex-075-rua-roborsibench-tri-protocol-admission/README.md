# Codex 075 · RoboRSIBench/ASPIRE tri-protocol admission

This package compiles a **score-free** matched RUA plan for the three mature
RoboRSIBench protocols:

- `zero-shot`: Exam starts from the baseline policy;
- `direct`: the same target is practiced in Playground, then Exam starts from a
  frozen same-task snapshot;
- `transfer`: registered ancestor tasks are practiced, then the target Exam
  starts from the frozen dependency-DAG snapshot.

The compiler is an admission artifact, not a result. It does not start a
worker, import the RoboRSIBench official score, touch the sealed LIBERO object
tasks 7–9, or alter the frozen P0 denominator. Every Exam row still requires
Codex 064, the host-owned perturbation receipt, the independent VLA-Diag
physical checker, strict/strict20/relaxed/weak labels, and CPU/no-render replay.

## Smoke plan

The default plan uses the documented supermarket `B1` candidate with `A1/A2`
ancestor declarations, two independent Exam seeds, and `clean` plus one
vision-occlusion condition. It is deliberately only a candidate plan; it does
not claim that the private RoboRSIBench policy bundle is present or that the
candidate was run.

```powershell
python experiments/shared/codex-075-rua-roborsibench-tri-protocol-admission/tri_protocol_admission.py `
  --out artifacts/rua/codex-075/tri_protocol_matrix.json
```

For a custom task manifest:

```powershell
python experiments/shared/codex-075-rua-roborsibench-tri-protocol-admission/tri_protocol_admission.py `
  --tasks path/to/tasks.json `
  --seeds 0 1 `
  --conditions clean language_paraphrase vision_occlusion `
  --out artifacts/rua/codex-075/tri_protocol_matrix.json
```

The output has no physical trials and no official score. The next real-run
sequence is:

```text
policy bundle + Codex 049 preflight
→ RoboRSIBench plan/run/inspect
→ Codex 064 evidence gate
→ independent VLA-Diag checker
→ CPU/no-render replay
```
