# Codex 096 · Full-horizon, paired Pi0.5 extensions

Independent of P0, no sealed tasks, no native ranking. Frozen before rollout:
`plan.json` (`fixed_plan.py` verifies against the original LF-normalized v2
manifest). Unique execution key = plan digest + pinned checkpoint + row id.
Each of 12 task/init pairs (068 retry5, including its numeric policy seeds)
gets one clean control reused for six interventions: easy paraphrase, medium
attribute/relation removal, blur, 3-tick delay, execution noise and dynamics.
The 12 proprioception dropout slots are **NC** because this configuration does
not consume proprioception. No trials for these slots. This is not a replay of
identical policy randomness: besides Python/NumPy/Torch the new runner explicitly
resets OpenPI's JAX key per episode. No state or action queue crosses episodes.

## Before looking at outcomes

- 84 rollouts, 27,720 active policy steps. 10 action-free settling ticks (open
  gripper); then 220/280/300/520 **actual policy steps**, respectively. The
  environment's goal flag never terminates control. No zero-action suffix.
- A fresh simulator per row. The policy receives only 256px external and wrist
  RGB, ordinary robot state and instruction. No target state, task id, variant,
  simulator clock or hit flags. Every action, hidden state digest, queue refill,
  blocking predict time, wall and MuJoCo clock recorded. Warmup separately on
  zeros. `rtf` = sim / wall (041 convention); wait / sim is also reported, not
  the frozen Pace score. Report full horizon **and** time to first independent
  goal if reached. This is lockstep; not a physical-time deployment test.
- Replay every action with CUDA hidden and no renderer. Require parity of
  qpos/qvel/ctrl/act at **every step**. BDDL conjunction and monitored finger
  contacts determine strict, relaxed, strict20/followed (unchanged Core rules).
  No replay/clock/manifest match: no score. No-op language edits are not
  credited as perturbations. Ambiguous prompts measure retention of the original
  goal only, not whether a different valid interpretation was wrong.
- Candidate weak completion: final ten goal frames, no finger contact with a
  primary target during those frames, and no unrelated movable object moves
  **more than 2 cm or 15 degrees** from its settled pose at any sampled tick.
  Exclude task targets and designated receivers. This can count benign brushes
  and multiple attempts; a strict endpoint can still have collateral damage.
  Thresholds are exploratory, not calibrated universal measures of harm.
- Report each condition separately and paired deltas, not a pooled leaderboard.
  No training-exposure or architecture claim; one initial state per task.

## Execution

From a provisioned OpenPI + LIBERO checkout (same stack as Codex 068):

```bash
D=experiments/shared/codex-096-pi05-fixed-horizon-paired
python "$D/fixed_plan.py"
BASE=/path/to/runtime OUT=/path/to/fresh-output GPU=0 bash "$D/run_shard.sh" libero_spatial
```

Repeat for `libero_object`, `libero_goal`, `libero_10` on separate free devices
with the same OUT. The runner refuses to overwrite any shard. It hashes all
16 weight files and verifies the OpenPI revision; see `run_shard.sh` for paths.
A completed rollout by itself is not an admitted score.

## Interrupted workers

After verifying the original process exited, use the same command with
`--resume` after the suite name. A per-suite lock protects new workers. The
runner reuses only complete files with matching plan, runtime, row and tick
sequence. New attempts write a separate runtime record; the replay gate still
checks the actual states. `*.partial` is never treated as evidence.

On H20-96-3 the first spatial and goal processes disappeared after 1 and 0
finalized rows, respectively (no Python traceback). Retain the spatial clean
trace; no change to pairing, policy, action, horizon or score.
