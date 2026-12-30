# Compare two supervisors without assuming the second image matches

[Registration](../2026-12-31-codex-330-rua-tabletop-paired-peers.md) · [CPU peer and verifier](audit330.py) · [Paired reader](pairs330.py) · [2B source](../codex-329-rua-tabletop-small-peer/README.md) · [Pilot controls](../codex-328-rua-tabletop-audit/README.md)

## What counts as a comparison?

Each supervisor uses the same physical host, CPU thread budget, question order, two cameras, available skills and stopping rule. The registered 8B CPU profile is distinct from the [device-specific 8B profile](../codex-320-rua-composed-peer/README.md). A gate or participant ledger from one cannot stand in for the other.

- **Whole sessions:** match all 16 initial positions, including early stops. For the directed comparison 2B → 8B, report both, gains, losses and neither. These positions come from four resets of a single object pair. They are not 16 independent tasks.
- **Required switches:** hold the instruction fixed and compare both initial deliveries. Determine from the physical controls whether a switch is necessary at the requested destination for B. Count both correct commands **and** both completed paths. The denominator depends on the endpoint, not the model.
- **Individual calls:** the first location and intent questions must match in input bytes, instruction and tokenization. After one supervisor waits and the other retries, the second views may differ. Report neither asked, one side only, different inputs and identical inputs separately. Compare answers only on the last subset. A repeated input still incurs a new call.
- **Clocks:** the worker record includes preprocessing and forward service, not pure model compute. It is inside the exchange, which is inside host waiting. See [the clock contract](../../../docs/vla_diag_rua_fairness.md). A paired outcome difference alone does not identify the effect of parameter count, training exposure, or architecture.

## Prepare or test the reader

```sh
D=experiments/shared/codex-330-rua-tabletop-paired-peers
python -B -I -S -m unittest discover -s "$D"
python -B -I -S "$D/audit330.py" prepare fresh-8b-peer
```

Run from the checkout root with Python 3.10+ and the standard library. The tests use synthetic records. The four-file bundle keeps the [original worker filename and CPU protocol](../codex-329-rua-tabletop-small-peer/README.md#prepare-a-fresh-worker-directory); only the identity and version-locked checkpoint metadata change. No weight is distributed. Use the [8B snapshot](../codex-030-benchmark-execution/router8_pin.json) for this bundle. Never reuse the other model's anchor, receipt, or run directory. Do not supply scoring code, historical outputs or controls to the running peer.
