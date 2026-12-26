# Codex 071 · first-wave RUA/RSI matrix

This package compiles the 12-task first-wave candidate list from Codex 070 into
a paired, score-free RUA evaluation matrix.

## Default matrix

- 12 candidate RoboDojo tasks;
- 2 seeds (`0`, `1`);
- clean + five perturbation families;
- Playground clean rows: `24`;
- Direct Exam rows: `144`;
- Transfer Exam rows: `144`;
- total planned rows: `312`.

Every perturbed row is paired to a clean row with the same task and seed. Every
Transfer row uses the Direct clean run as its source frozen snapshot. The
condition label is host-owned and hidden from the policy. OOD is disabled by
default and requires an explicit exposure contract.

This is a **planned matrix**, not a result. It does not start a worker, create a
physical trial, import an official score, or alter the frozen P0 denominator.

## Verification

```powershell
python -m unittest discover `
  -s experiments/shared/codex-071-vla-diag-rsi-firstwave-matrix `
  -p "test_*.py" -v

python experiments/shared/codex-071-vla-diag-rsi-firstwave-matrix/rsi_firstwave_matrix.py `
  --out artifacts/rua/codex-071/firstwave_matrix.json
```

The checked-in default matrix is `matrix_rsi_firstwave_v1.json` with
`matrix_sha256=ff93421ae2bdfd018ebe8fd53652d39feabfd5164199b7fcd57b833c4a05c3e7`.

The next runner must feed each exam row to the Codex 070 transfer admission,
then to the existing ASPIRE-shaped Worker IPC and finally to the independent
VLA-Diag checker/CPU replay gate.
