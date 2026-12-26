# Codex 052 · FastWAM independent physical checker and terminal hold

The official RoboTwin runner stops as soon as `task_env.eval_success` becomes
true.  That is insufficient for VLA-Diag: it cannot establish terminal hold,
strict20, later drift, or an independent physical score.

This experiment wraps the pinned runner without importing its success flag as a
score.  After the first success, it repeats the last qpos action and records
one independent geometry snapshot on every `check_success` physical control
frame.  For `lift_pot` the checker records pot pose, both TCPs, both pot
contact points, height, upright alignment, and scene contact count.

The fixed thresholds are in `contract.json`.  The artifact is still not a
final benchmark result until the same archived actions pass a CPU/no-render
replay.  `official_eval_success` and the independent checker result are kept
as separate fields.

## Remote launch shape

Copy `run_fastwam_independent_check.py` beside the Codex-050 remote runner,
then run from the RoboTwin root with an already-running FastWAM server:

```bash
CUDA_VISIBLE_DEVICES=0 python experiments/codex-052/run_fastwam_independent_check.py \
  --trace-path /data/chenqihang/robotwin-vla-diag-run/traces/codex-052/lift_pot_seed0.json \
  --hold-frames 20 --max-hold-calls 60 \
  --task_name lift_pot --task_config demo_clean --policy_name FastWAM \
  --host 127.0.0.1 --port 18766 --protocol ws \
  --root_dir /data/chenqihang/robotwin-vla-diag-run --device_id 0 \
  --seed 0 --test_num 1 --expert_check false \
  --additional_info 'ckpt_name=fastwam-robotwin,action_type=joint,checkpoint_path=/data/chenqihang/robotwin-vla-diag-run/checkpoints/fastwam-robotwin/model.safetensors,dataset_stats_path=/data/chenqihang/robotwin-vla-diag-run/checkpoints/fastwam-robotwin/robotwin_uncond_3cam_384_dataset_stats.json,allow_dummy_policy=false'
```

The command does not stop or restart either existing policy server.  Before
running it, verify the chosen simulator GPU is idle and record the process
list.  The resulting JSON remains evidence-only until Codex-053 attaches
CPU/no-render replay.

## 2026-12-26 physical evidence

The canonical run used the fixed expert-feasibility path (`expert_check=true`),
RoboTwin revision `11702113eb0ef07d57222e2de88770d020b925c5`, XPolicyLab
revision `e17e8b0934d193374a1aa16d90c9f0c64ca46d2e`, simulator GPU 2 and a
separate FastWAM server on GPU 7 / port 18768.  It produced:

- official evaluator return: `1/1`;
- 131 policy actions, 132 observations and 8,058 independent physical-state
  snapshots;
- first independent strict frame: `8038`;
- terminal hold: `20/20` physical frames, all strict;
- independent `strict=true`, `strict20=true`, `relaxed=true`, `weak=true`.

A secondary `expert_check=false` run is retained as an audit of the instruction
initialization path.  Both runs remain evidence-only.  `provenance_receipt.json`
records the hashes and explicitly keeps `admitted_physical_trials=0` until the
archived action sequence passes CPU/no-render replay.  The official success
flag is never imported as the VLA-Diag score.
