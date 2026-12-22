# VLA-Diag Stage 8 Complete 13-Arm Intervention Audit (`P0-8`)

Independent recalculation and full 13-arm reporting package for `EXPERIMENT_PLAN.md` (`v1.0`) item `P0-8`:

- Recomputes every arm's 4-suite clean retention (`185` episodes across 37 unsealed tasks), `Δ` vs `Base_smol` and `R0_ctrl`, unseen `libero_object[3..6]` `Core-48` recovery (`E0`, `E1`, `E4-static`), `strict20 / followed`, and collateral contact (`other_run3`) directly from the CPU-verified Stage 8 tables.
- Reports all 13 arms side by side (`0/13` passing the joint unseen-repair + clean-retention dual gate) without cherry-picking.

## Reproduction

```bash
python experiments/shared/vla-diag-stage8-13arm-audit/build_stage8_13arm_audit.py
python -m unittest discover -s experiments/shared/vla-diag-stage8-13arm-audit -p "test_*.py" -v
```
