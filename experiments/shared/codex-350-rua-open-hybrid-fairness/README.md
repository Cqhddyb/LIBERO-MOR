# Codex 350 · Open-RUA Hybrid contract and fairness gate

This is a **score-free adapter contract**, not a new model result. It turns the
useful engineering lessons in the external report and the public RoboRSIBench-style
Open-RUA Hybrid interface into checks that belong in VLA-Diag:

- the brain may write actions directly;
- a delegated cerebellum/skill worker may write a continuous action;
- control can be handed back only at a declared block boundary;
- an issued action is never retroactively cancelled;
- a continuous vector is the unit of comparison, not a lossy skill label;
- both workers receive one fresh, immutable observation packet per tick, with a bound instance/tick source stamp;
- camera acquisition, both policy calls and dispatch belong to the same
  matched control clock;
- unknown execution is preserved and never retried or scored;
- only the independent VLA-Diag physical check can admit a future score.

The four declared tracks are:

1. `direct`: brain writes every tick;
2. `delegated`: cerebellum/skill worker writes every tick;
3. `hybrid_commit`: brain chooses the writer at a block opening and the choice
   is fixed for that block;
4. `hybrid_reclaim`: a later opening can reclaim the next block, but it cannot
   rewrite the already-issued prefix.

This module deliberately does **not** import the external RoboRSIBench runtime,
launch a simulator, start third-party perception services, read the sealed
`libero_object` tasks 7--9, or emit a success score. It is intended to run
before a separate physical-trial registration.

## Files

- `open_hybrid_profile.py`: pure-Python schema, tick validator, matched-track
  comparison and score-admission gate;
- `test_open_hybrid_profile.py`: unit tests for continuous action integrity,
  observation caching, clock accounting, writer provenance, unknown execution
  and fairness comparison;
- `profile.json`: example 20 Hz / 280-tick contract, with zero physical trials.

## Local verification

```powershell
python -m unittest discover -s experiments/shared/codex-350-rua-open-hybrid-fairness -p "test_*.py" -v
python experiments/shared/codex-350-rua-open-hybrid-fairness/open_hybrid_profile.py
```

A passing contract test is not a physical RUA result. A future physical run
still needs a separately committed manifest, a real worker IPC receipt,
service-health evidence, independent strict/strict20/relaxed/weak checking,
terminal replay, and a CPU/no-render replay.
