# claude-001: Formal Stage 5/6 pi0.5 diagnostic battery & 4-sentinel unification

See the [preregistration and report](../2026-12-19-claude-001-pi05-formal-battery.md).
Tasks `7–9` (`reserved` holdout split) remain strictly sealed (`0` reads, `0` renders, `0` rollouts).

## Scope

1. **Formal `π0.5` Stage 5 & Stage 6 core battery (`256` trajectories on diagnostic tasks `3–6`)**:
   - `init 0–2` (`12` quartets = `48` conditions): `E0` (280 steps), `E1` (step-36 approach handoff + policy reset/queue flush, 244 steps), `E4-static` (step 110–130 static zero-arm release + policy reset/queue flush, 235 steps).
   - `init 3–9` (`28` quartets = `112` conditions): `E0` (280 steps), completing all `160` (`40` quartets) Stage 5 counterfactual natural trajectories matching `codex-007` / `codex-017`.
2. **Unified 4-sentinel CPU contact replay & scoring (`0` new GPU runs for prior models)**:
   - Re-scores `codex-007` / `codex-017` `E0` (`480` trajectories across `INTACT-zero`, `SmolVLA`, `OpenVLA-OFT`) and CPU-replays `codex-011` archived diagnostic `E1` + `E4-static` actions (`192` trajectories across `SmolVLA`, `OpenVLA-OFT`) under the frozen `021` dual-tier (`strict`/`relaxed`), 20-step retention (`strict20`), long-tail drift (`endpoint_strict_loss`), and incidental contact (`other_total3`, `other_run3`) scorer.

## Local verification

```powershell
python -m unittest discover -s experiments/shared/claude-001 -p "test_*.py" -v
```
