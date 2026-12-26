# Codex 081 · frozen Core full-process paired matrix

This experiment compiles the existing frozen 20-task / 560-episode LIBERO Core
manifest into an explicit clean-versus-perturbed pairing matrix.

The result is a planned evidence matrix, not a new score.  It preserves the
frozen denominator and sealed-task boundary while making the clean reference
for every probe mechanically checkable:

```text
560 total rows
100 clean s0 rows
460 perturbed rows
100 pair groups (task × init slot)
```

Every row carries the hidden-condition flag, its same-task/init `paired_clean_id`
and the five required artifact hashes.  No official success flag or model score
is imported.

## Generate and verify

```powershell
python experiments/shared/codex-081-full-process-core-paired-matrix/paired_matrix.py `
  --out artifacts/benchmark/full_process_core_paired_matrix_v1.json

python -m unittest discover `
  -s experiments/shared/codex-081-full-process-core-paired-matrix `
  -p "test_*.py" -v
```
