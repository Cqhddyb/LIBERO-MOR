# Compare two supervisors without assuming the second image matches

[Registration](../2026-12-31-codex-330-rua-tabletop-paired-peers.md) · [CPU peer and verifier](audit330.py) · [Paired reader](pairs330.py) · [2B source](../codex-329-rua-tabletop-small-peer/README.md) · [Pilot controls](../codex-328-rua-tabletop-audit/README.md)

## Verified pilots: higher completion, no increase in required switches

[Paired counts](paired.json) · [8B host](pilot/ledger.json.gz) · [Worker](pilot/worker.json.gz) · [Receipt](pilot/receipt.json.gz) · [8B report](pilot/card.json) · [2B source and report](../codex-329-rua-tabletop-small-peer/README.md)

![The 8B supervisor finished nine positions to the 2B supervisor’s four. Both succeeded on one of six required switches. Only seven second questions had identical inputs.](paired.svg)

The 8B supervisor finished strictly on **9/16**, compared with **4/16** for 2B. Three positions passed under both, six only with 8B, one only with 2B, and six under neither. With the same instruction and a physical need to switch, both passed **1/6**, on **different** pairs. With the same observation but opposite instructions, the corresponding counts are 3/6 (8B) and 0/6 (2B). A pass requires both commands and both strict finishes. These two axes reuse the same trials.

**Check what was actually reported.** The first location and goal calls matched across supervisors in all 16 positions per field. The 8B supervisor answered `false` (wooden tray under this [coding](../../../scripts/vla_diag_rua_return_probes.py)) on **all 16 location questions**, including eight repeated questions. That gives 8/16 correct locations, or 4/8 distinct observations. Its goal was right in 13/16. Seven of its nine correct wait/retry decisions followed two correct answers, two followed two wrong answers. It retried 2/8 correct placements and only 3/8 wrong placements. A constant location answer does not prove the model ignored the images in every other question.

**Do not compare all second calls as if they matched.** The 8B supervisor routed B correctly 16/16, but only **7/16** second inputs were identical across the two runs. Of those seven, the answers matched on six. Six other positions reached different images, three reached only the 8B second call, none only the 2B call and none stopped on both sides. Both supervisors returned every issued block on time. Different stop counts mean the simulation budgets actually consumed differ. Service includes preprocessing and is not an additional charge on top of waiting.

The overlap with strict success is a **descriptive cross-check**, not another primary metric: the two-wrong group accounted for 2/9 strict finishes for 8B and 4/4 for 2B. To reproduce the former, run the [2B cross-check](../codex-329-rua-tabletop-small-peer/README.md#recorded-pilot-the-right-first-command-need-not-mean-two-right-answers) with this directory and `import audit330 as a`; the four counts are `4 8 2 9`.

### Rebuild the numbers and picture from both sealed pilots

```sh
S=experiments/shared/codex-329-rua-tabletop-small-peer
D=experiments/shared/codex-330-rua-tabletop-paired-peers
SS=4dde074112bfaf81de16243ad5ea1eb9822643d14c65ff147bf4faf93dba308c
SA=e4ea4ed9efd614eec7e942d63bb4b3989e9e928e3986da1b4deaff98eec79d77
LS=1b2d1b4ab0aaacadc62e738cb1427cf942c22bc1390d601935a10f2f9c08a19a
LA=3ab69ba37bfde0ed1aaacbd860dd42b1e00757f9c794c8981a2e425306c7bf0a
python -B -I -S "$D/audit330.py" verify "$D/pilot" --seal "$LS" --anchor "$LA"
python -B -I -S "$D/audit330.py" pair "$D/pilot" --seal "$LS" --anchor "$LA" \
  --small "$S/pilot" --small-seal "$SS" --small-anchor "$SA" --verify "$D/paired.json"
python -B -I -S "$D/card330.py" --large "$D/pilot" --large-seal "$LS" --large-anchor "$LA" \
  --small "$S/pilot" --small-seal "$SS" --small-anchor "$SA" --verify "$D/paired.svg"
```

Canonical comparison SHA-256 `0f2a0eb8624eed6b6f83458451898eae320ae9d80984cc13e0b0066f92de9b7b`; SVG (LF) `feef713c1349bda687dbd533690b0931bdc3b73421063f19c570ef20bdcd5e0e`. This checks the published receipts and calculations without rerunning models or physics.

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
