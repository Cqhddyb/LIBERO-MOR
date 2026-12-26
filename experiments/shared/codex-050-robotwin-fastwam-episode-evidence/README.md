# Codex 050 · RoboTwin FastWAM episode evidence

This experiment instruments the official RoboTwin/XPolicyLab evaluator through
an import-time wrapper.  It records observation summaries, policy RPC timing,
executed action vectors, and the official evaluator return without changing the
official policy server or importing `eval_success` as a VLA-Diag score.

The output is a trace receipt only.  A physical episode enters VLA-Diag only
after an independent checker, strict/strict20/relaxed/weak scoring, and
CPU/no-render replay are attached.

Local tests:

```powershell
python -m unittest discover -s experiments/shared/codex-050-robotwin-fastwam-episode-evidence -p "test_*.py" -v
```

Remote launch shape (from the RoboTwin root):

```bash
python scripts/run_fastwam_trace.py \
  --trace-path /data/chenqihang/robotwin-vla-diag-run/traces/codex-050-lift-pot-seed0.json \
  --task_name lift_pot --task_config demo_clean --policy_name FastWAM \
  --host 127.0.0.1 --port 18765 --protocol ws --root_dir /data/chenqihang/robotwin-vla-diag-run \
  --device_id 2 --seed 0 --test_num 1 \
  --additional_info 'ckpt_name=fastwam-robotwin,action_type=joint,checkpoint_path=/data/chenqihang/robotwin-vla-diag-run/checkpoints/fastwam-robotwin/model.safetensors,dataset_stats_path=/data/chenqihang/robotwin-vla-diag-run/checkpoints/fastwam-robotwin/robotwin_uncond_3cam_384_dataset_stats.json,allow_dummy_policy=false'
```

The policy server is expected to be already running and is not stopped by the
wrapper.  The trace must retain the task seed, official result, policy server
revision, checkpoint hashes and source revisions beside the JSON trace.

## Codex-050 pilot receipt (2026-12-26)

One official FastWAM `lift_pot / demo_clean / seed=0` episode was traced on
RoboTwin revision `11702113eb0ef07d57222e2de88770d020b925c5` with the
XPolicyLab revision `e17e8b0934d193374a1aa16d90c9f0c64ca46d2e`.  The pinned
`safetensors` checkpoint and dataset-stat hashes are recorded in
`provenance_receipt.json`; the official evaluator returned `1/1` after 111
executed control steps.  This is **not** a VLA-Diag score: the official
runner stopped at its first success, so no independent checker, post-success
20-step hold, relaxed/weak score, or no-render replay is claimed.  The
receipt explicitly keeps `physical_trials=0`, `model_scores=0`, and
`official_score_imported=false` until Codex-051/052 attach those gates.
