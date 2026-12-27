# Codex 092 / ASPIRE API ledger preregistration

## Question

Can the documented RoboRSIBench/ASPIRE API be made observable at method level
without importing the external policy, double-counting trace artifacts, or
turning official declarations into VLA-Diag scores?

## Decision

Yes. The ledger is a score-free evidence layer. It records explicit API method
names from call spans and trace events, keeps model-usage reports separate, and
fails closed on the sealed LIBERO object tasks 7--9, official score import,
physical trials, or model-score emission.

## Scope

This step does not start ASPIRE, third-party services, a simulator, or a GPU.
It does not change the frozen denominator or `EXPERIMENT_PLAN.md`. The actual
RUA result still requires a trusted policy bundle, service-health receipts,
independent physical checking, and CPU/no-render replay.

## Acceptance

- explicit method counts for the documented API are emitted;
- call spans and event counts remain separate;
- `model-usage.json` is evidence only and never added to trace totals;
- receipt-only inputs are marked `unobserved`, not zero;
- strict/strict20/relaxed/weak stay `not_emitted`;
- all tests pass and the experiment is committed independently.
