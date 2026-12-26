# Codex 085 · equal-budget repair depth classifier

This experiment makes the D0/D1/D2 attribution rubric executable without
silently converting an unresolved failure into an architecture claim.

It implements the thresholds in `BENCHMARK_V2_1_CAPABILITY_SPEC.md`:

- `Interface-Fixable`: inference-side repair `R_eng >= 0.70`;
- `D0_Surface_DR_Gap`: `R_S2 >= 0.70`, clean drop `<= 5 pp`;
- `D1_Data-Recoverable_Gap`: `R_S2 < 0.70`, `R_S3 >= 0.70`, clean drop `<= 5 pp`;
- `Partial_Recovery`: `0.50 <= R_S3 < 0.70`, clean drop `<= 5 pp`;
- `D2_Intrinsic_Model_Hard_Boundary`: `R_S3 < 0.50` or clean drop `> 5 pp`.

Every outcome must bind the exposure ledger, train/eval split, equal-budget hash,
hidden condition and sealed-task guard. The classifier remains score-free with
respect to official RoboRSIBench scores and never unlocks the final
architecture-vs-exposure conclusion by itself.

## Contract-only artifact

```powershell
python experiments/shared/codex-085-repair-depth-classifier/repair_depth_classifier.py `
  --out artifacts/benchmark/codex-085/repair_depth_report_v1.json
```

For actual equal-budget outcomes, pass a JSON list with `--outcomes`. The
required fields are demonstrated in the tests and must contain real evidence
hashes; placeholders are not admissible for a scientific claim.

## Test

```powershell
python -m unittest discover `
  -s experiments/shared/codex-085-repair-depth-classifier `
  -p "test_*.py" -v
```
