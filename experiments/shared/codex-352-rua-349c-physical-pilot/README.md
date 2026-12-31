# Codex 352 · 349C Open-RUA Hybrid physical pilot registration

This is a **plan-only** registration after the Codex 349C offline qualification.
It does not issue a physical trial, start a simulator, or produce a score.

The selected strata are fixed by the committed offline screen:

- `main / layout 0 / companion 3`;
- `kitchen / layout 0 / companion 4`;
- `study / layout 2 / companion 5`.

Both fitted motion libraries remain explicit (`bank1_butter` and
`bank2_chocolate_pudding`). We will not describe this as full-model zero-shot:
the qualification only establishes what the action-demonstration stage saw.
The 24 planned cells are 6 selected target-side rows × 2 fitted libraries ×
2 host modes (`serial` and `concurrent_3host`). Planned keys are deterministic,
unique and **not issued**.

Every future physical cell must satisfy:

- 20 Hz, 280 ticks, 120 s matched control wall-clock;
- one fresh shared observation packet per tick;
- instance/source stamps bound to the tick;
- two independent worker processes and continuous actions;
- no implicit camera reads or double-counted cache time;
- independent terminal replay and CPU/no-render replay;
- unknown execution preserved, never retried and never scored;
- no use of `libero_object` tasks 7–9, no use of current 332 answers, and no
  changing the selected list after seeing outcomes.

## Current state

- `simulation_issued = false`;
- `physical_trials = 0`;
- `scores_eligible = false`;
- `sealed_holdout_touched = false`.

The next real run needs a separate execution commit, resource lock and host
health receipt. This contract alone does not authorize a run.
