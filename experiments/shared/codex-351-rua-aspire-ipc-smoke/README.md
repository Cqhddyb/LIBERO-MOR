# Codex 351 · ASPIRE-shaped external worker IPC smoke

This is the first **real subprocess** check for the external RUA seam. It is
not a physical experiment and it does not import or execute the official
RoboRSIBench runtime. A small worker process declares the same public shape as
`Policy(BasePolicy)`/`policy.py`; the host sends a bounded task and authorized
observation packets, validates continuous actions and request IDs, and emits a
zero-score receipt.

## What this closes

The earlier Codex 044 live-host work validated the host semantics in-process.
Codex 351 adds the missing process boundary:

- the worker is a separate Python process launched without a shell;
- only the task binding, allowed observation keys, current packet and action
  schema are sent;
- no evaluator state, success predicate, privileged state or official score is
  sent;
- every response is bound to the current request ID;
- skill-only output, wrong request IDs, unsolicited stderr and timeouts fail
  closed;
- a timeout or unknown execution is terminal for this smoke and is not retried;
- the returned receipt keeps `physical_trials = 0`, `model_scores = 0` and
  `official_aspire_score_claimed = false`.

The worker is a deterministic fixture for the IPC contract. It is not a VLA,
not a model checkpoint and not an evidence-bearing RUA score.

## Verification

```powershell
python experiments/shared/codex-351-rua-aspire-ipc-smoke/rua_aspire_ipc_smoke.py
python -m unittest discover -s experiments/shared/codex-351-rua-aspire-ipc-smoke -p "test_*.py" -v
```

A real external policy can replace `policy_worker.py` only after a separate
manifest pins its source tree, dependency revision, observation permissions,
action schema, reset behavior and time budget. Passing this smoke does not
authorize a physical run or replace the independent VLA-Diag Check.
