# Codex 357 · RoboTwin FastWAM candidate Diagnostic Card

This is a **provenance integration**, not a new rollout. It binds the existing
Codex 052 independent physical checker and Codex 106 CPU/no-render projection
replay into the common Codex 041 Full-Process Card schema.

The source evidence is strong enough to produce one clean extension episode:
`lift_pot / demo_clean / seed=0`, with strict, strict20, relaxed and weak all
true and 20/20 terminal-hold frames. The Codex 106 replay is explicitly bound
to the Codex 052 trace by the archived trace-file hash, canonical trace hash,
recomputed action hash, and recomputed geometry hash.

The card reports only the process event that the trace actually instruments:
`terminal_hold` at physical frame 8039. Route, grasp, transport, release, drop,
regrasp and recovery are **unobserved** (`0/0`, not `0/1`). There is no training
exposure ledger, so `seen_status` is `unknown` rather than an inference from
`instruction_type=seen`.

It is **not** added to the native LIBERO leaderboard or the main WAM denominator:
there is only one clean extension episode, no perturbation battery, no OOD
exposure ledger and no multi-task WAM release. The release therefore keeps
`candidate_score_eligible=false`, `main_denominator_included=false`,
`physical_trials=0` and `model_scores=0`.

## Verification

```powershell
python experiments/shared/codex-357-robotwin-candidate-card/build_candidate_card.py
python -m unittest discover -s experiments/shared/codex-357-robotwin-candidate-card -p "test_*.py" -v
```

The builder independently re-runs the Codex 106 archive derivation before
accepting the receipt. It rejects any drift in the trace, action sequence,
matched physical prefix or archive digest.
