# Codex 034 / AT12: extension task-bank physical-feasibility gate

## Scope

This step turns the existing Atlas candidate bank and its independent physical
receipts into one auditable extension gate. It does not run a learned policy,
does not alter the frozen Core manifest, and does not add any Core or Pace row
to a model denominator. `libero_object` tasks 7--9 remain sealed.

## What is being added

`experiments/shared/codex-031-atlas/extension_bank_gate.py` binds:

- `candidate.json`: syntax, uniqueness, balance and hash of the 4-arena bank;
- `reset.json`: paired reset/handover equality on 20 groups and 40 branches;
- `dual_census.json`: the independent positive-control physical census.

The gate reports the extension bank separately from native VLA scores and
rejects any learned-policy score claim. Future learned-policy runs may only use
the positive-control-witnessed starts after a new model-specific manifest is
registered; the 12 failed physical starts stay visible and excluded rather than
being silently replaced.

## Current evidence

The existing candidate bank contains 4 arenas, 180 scene graphs, 900 matched
starts, 1,080 scene tasks, 210 semantic goals and 5,400 request variants. The
reset receipt covers 20 matched groups and 40 branches with no exception. The
positive-control receipt covers 180 semantic groups and 360 physical trials:
348 strict, 345 strict20/followed, zero wrong-target rows and zero
`other_run3`. These are physical feasibility witnesses, not learned-policy
results; the gate records `policy_runs = 0` and `learned_policy_score = null`.

## Commands

```text
python experiments/shared/codex-031-atlas/extension_bank_gate.py \
  --out experiments/shared/codex-031-atlas/extension_bank_gate.json
python -m unittest experiments/shared/codex-031-atlas/test_extension_bank_gate.py -v
python experiments/shared/codex-031-atlas/extension_bank_gate.py \
  --verify experiments/shared/codex-031-atlas/extension_bank_gate.json
```

The next separate experiment is a learned-policy extension pilot using the
eligible witnessed starts, with a new model/task manifest and independent CPU
replay. No historical result is reused as that score.
