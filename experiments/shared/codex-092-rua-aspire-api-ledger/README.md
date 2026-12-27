# Codex 092 · RoboRSIBench/ASPIRE method-level API ledger

This experiment turns the documented ASPIRE API boundary into a standardized,
score-free process artifact. It reads a Codex-090 normalized receipt and,
optionally, a public ASPIRE/CaP run tree. It counts only **explicit** API method
names in trace events or call spans; generic event categories are not promoted
to API calls.

The ledger keeps four evidence sources separate:

- `trace/events.jsonl`;
- `trace/calls/*` spans;
- `trace/model/turns.jsonl`;
- `model-usage.json`.

This avoids double-counting an action that appears in both an event and a call
span. `api.model.open`, `api.model.coding`, `api.model.request`, and
`api.model.request.attempt` are surfaced separately, which is needed for
real-clock, retry, and policy-vs-gateway accounting.

It never imports `policy.py`, never starts services, and never emits strict,
strict20, relaxed, or weak scores. Official `done()`/`report.json` fields remain
evidence only. The independent physical checker and CPU/no-render replay remain
the owners of score labels.

## Run

```powershell
python experiments/shared/codex-092-rua-aspire-api-ledger/aspire_api_ledger.py `
  --receipt artifacts/rua/codex-090/aspire-b1-seed0-normalized.json `
  --run-root runs/aspire-b1-seed0 `
  --out artifacts/rua/codex-092/aspire-b1-seed0-api-ledger.json
```

A receipt-only run is allowed and records the method coverage as unobserved.

## Verification

```powershell
python -m unittest discover `
  -s experiments/shared/codex-092-rua-aspire-api-ledger `
  -p "test_*.py" -v
```

## Current status

This is a protocol and evidence-layer addition. It does not claim a real
ASPIRE run; the private `policy/aspire` bundle and external service health are
still required before a physical RUA result can be admitted.
