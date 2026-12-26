# Codex 062 · RoboRSIBench ASPIRE runner binding

This experiment uses the public RoboRSIBench/ASPIRE command contract as the
**RUA execution front-end** without importing its official score.

It converts the documented sequence

```text
roborsibench plan → roborsibench run → roborsibench inspect
```

into a reproducible, fail-closed launch plan.  The binding does not start
third-party perception services, import an ASPIRE success flag, or create a
physical trial.  It is the safe seam between the already implemented
`Policy(BasePolicy)`/IPC/evidence gates and a real RoboRSIBench checkout.

## Why this is useful for VLA-Diag

- `direct` and `transfer` are kept as explicit RUA conditions;
- the ASPIRE policy root and runtime launcher are pinned before launch;
- the preflight receipt is required before a plan becomes `ready`;
- service health, Worker IPC, ASPIRE lifecycle evidence, independent Check and
  CPU/no-render replay remain separate admission gates;
- the official ASPIRE score never enters a VLA-Diag denominator.

The ASPIRE scene bank is a separate RUA track.  Its outcomes must not be pooled
with the frozen LIBERO VLA tables, although both tracks can emit the same
full-process Diagnostic Card fields.

## Dry-run

```powershell
python experiments/shared/codex-062-rua-aspire-runner-binding/roborsi_aspire_runner.py `
  --policy-root C:\path\to\RoboRSIBench\policy\aspire `
  --runtime-launcher C:\path\to\RoboEvolve\script\launch\roboevolve-python.sh `
  --output-root C:\path\to\runs\aspire `
  --protocol direct --scene supermarket --target A1 `
  --preflight-receipt artifacts\rua\aspire_preflight.json `
  --out artifacts\rua\codex-062\launch_plan.json
```

If the official `roborsibench` executable is not on `PATH`, the plan remains
`awaiting_runner`; that is an honest infrastructure state, not a score.

## Admission after the dry-run

A real RUA episode still needs:

1. a trusted RoboRSIBench checkout and pinned ASPIRE policy tree;
2. manual SAM3/Contact-GraspNet health receipts;
3. isolated Worker IPC and `plan.json`/`model-usage.json`/frozen-skill evidence;
4. an independent VLA-Diag physical Check producing strict/strict20/relaxed/weak;
5. CPU/no-render replay and the Codex 058 full-process card bridge.

This experiment itself has `physical_trials = 0` and `model_scores = 0`.
