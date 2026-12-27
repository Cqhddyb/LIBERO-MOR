# Codex 095 · Pi0.5 first-hit censoring audit (language + multi-axis)

`evaluate_vla.execute_policy_episode` breaks on success. `BDDLBaseDomain.step`
also returns the task-success flag as `done`. A bit-exact replay cannot recover
unrecorded actions. A new CPU/no-render BDDL replay of **068 retry5** on
H20-96-3, plus the independent **093** replay of **063 retry1**, show:

| Source | archived rows | exact end states | first and only goal frame = final recorded step | missing control steps | full-horizon eligible |
|---|---:|---:|---:|---:|---:|
| 063 · 4 clean + 20 interventions | 24 | 24 | 24 | 4,119 | 0 |
| 068 · 12 clean + 12 easy paraphrases | 24 | 24 | 24 | 3,931 | 0 |

These are 48 recordings, **not** 48 independent tasks. All endpoint outcomes
and strict20 are null. Do not cite the archived 093/094 0/24 strict or 24/24
weak as performance. We retain original artifacts and reject truncated inputs
in the legacy scoring paths. Do not append idle actions: run the actual policy
to the suite horizon. This only concerns the two v2 extensions, not Core-560.

## Reproduce

From the repository root, `python experiments/shared/codex-095-pi05-language-independent-checker/language_independent_checker.py`
checks the frozen manifest, selectors, original episode and replay receipts,
per-row seeds, terminal parity, step counts, independent goal events and the
saved audit. To regenerate language event evidence with the original traces
and the pinned simulator environment (`sim6_real` on the import path):

```bash
s=experiments/shared
export CUDA_VISIBLE_DEVICES='' MUJOCO_GL=disable PYTHONPATH="$PWD:$SIM_SITE_PACKAGES"
python "$s/codex-093-pi05-independent-physical-checker/pi05_independent_checker.py" \
  --libero-root "$PWD/libero/libero" --trace-root "$TRACE_ROOT" \
  --source-manifest "$s/vla-diag-v2-robustness/manifest_v2_core.json" \
  --results "$s/codex-068-v2-pi05-language-paraphrase/evidence/2026-12-26-H20-96-3-retry5/results.jsonl" \
  --out /tmp/independent068.json
python "$s/codex-095-pi05-language-independent-checker/language_independent_checker.py" --checker-068 /tmp/independent068.json
```

`language_events.json` projects only BDDL observations and terminal hashes,
not preliminary weak labels. The initial development replay also measured
motion; no motion or any-hit threshold is fitted or scored on these prefixes.
