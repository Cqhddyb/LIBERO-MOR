# Which tool-agent results are comparable?

Use **receipt-level evidence first**. A policy can be shown only two RGB views
and an opening, while its fixed skills use calibrated RGB-D estimates. That is
not an RGB-only system. Similarly, a cached model decision and a copied camera
frame have different timing and fairness implications.

```sh
D=experiments/shared/codex-113-rua-comparison-tracks
python "$D/tracks113.py"
python scripts/vla_diag_rua_tracks.py "$D/profiles.json" 031 100
python scripts/vla_diag_rua_tracks.py "$D/profiles.json" 111_same_masked 111_same_shown
python scripts/vla_diag_rua_tracks.py "$D/profiles.json" 112_direct_repeat 112_hybrid_cache
```

The first command revalidates the [source records](tracks113.py), rebuilds
[profiles](profiles.json) and checks [all 66 comparisons](card.json). The other
commands explain a specific comparison from those projections. No API calls,
model weights or simulation. The groups **overlap**; these are not additional
trials or independent samples.

| Allowed scope | Pairs | Interpretation |
|---|---:|---|
| Descriptive episode | 1 | 031 and 100 have the same 40 starts, tools and observation contract. Describe cell outcomes. Do not infer an effect of model size or a hardware speedup: 031 uses 110 fresh and 50 reused decisions, 100 uses 160 fresh decisions and a different runtime. |
| Feedback-only suffix | 3 | One comparison in 107 and two in 111. Only contrast the revealed practice outcomes within a fixed source on matched 240-tick prefixes; not a full policy score. Prompt length is not fixed. |
| Runtime control only | 6 | 112 replays the same eight command tapes. Hand-back and sensor overhead are auditable, not a model score. A pair differing in two settings is not a single-factor test. |
| Separate | 56 | Different panels, practice sources, decision windows or evidence types. Never silently score the intersection. |

No pair here has matched policy latency evidence. The distinction is between
lack of evidence and a measured zero. None authorizes a leaderboard ranking.

## Adapting an external evaluator

Use [`compare`](../../../scripts/vla_diag_rua_tracks.py) after validating the
original commands, observations, charged steps, scorer and independent replay.
This is a narrow Atlas comparison contract, not a generic attestation service.
`validate` rejects incomplete or extra fields. The CLI expects a JSON object
keyed by group name. See the published profiles for all fields.

1. Freeze each `id` independent of the candidate model (scene, start, updated
   goal, disturbance, timing). Commit `panel(ids)` in the plan **before**
   outcomes are inspected. Supply one independent receipt key per scheduled
   condition. A suffix requires the parent, command/state prefix and input
   packet digest as `basis`. For replays bind the exact source command tape.
2. Report `caller` and `tools` permissions separately; commit controller,
   prompts, service snapshots, score rule, policy and runtime versions. List
   exposure actually provided in the benchmark. Zero practice means no
   benchmark note, **not** lack of pretraining exposure. The practice digest
   binds example IDs per question before hiding or revealing labels.
3. Record ticks, frequency, live decision ticks and the response-token cap.
   Count fresh and reused calls only for the declared window. A continuation
   may replay earlier decisions but it cannot masquerade as a full episode.
4. Distinguish simulation lockstep from continuous execution. Set `timing_match`
   to null unless a trusted audit establishes an equivalent timing protocol,
   hardware, service boundaries and load. An identical string supplied by a
   model proves nothing. For continuous execution an unmatched time protocol
   also blocks physical comparison. The comparator does not grant rankings,
   infer architecture effects or certify data provenance from a profile alone.
