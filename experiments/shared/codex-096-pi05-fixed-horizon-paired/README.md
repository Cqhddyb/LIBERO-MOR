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
## Completed physical audit (Codex 096, 2026-12-27)

All 84 live rollouts were finalized on H20-96-3. The first `libero_10`
worker disappeared before finalizing any row. After EGL aborts including a
`mjr_readPixels` traceback, retries disabled GL threaded optimizations, did not
change the renderer sample count, and skipped every finalized trial. Each suite
has 21 full CPU/no-render replays; all 27,720 sampled states match the GPU-run
simulator digests (`qpos/qvel/ctrl/act`); clocks agree to 1 µs. The checker
parses goal atoms and invokes the environment's predicate primitives; it is
independent of the recorded success bit, **not** a second simulator or a second
implementation of the primitives. Arena receivers are resolved from the BDDL
region's declared owner, not an object-name prefix. Only the final unified
checker receipts are included. No resampling of completed rollouts.

After rollout, before aggregating scores, a stricter **input-only QC** was added:
quarantine any source block spanning multiple worker receipts. Spatial task
0 has equal settled physics and policy seeds but **different initial hashes for
both cameras** across the original clean, first retry and later worker. Two
actuator arms even start with different proposed actions than clean. Exclude
all seven rows of this block (including its clean reference); do not attribute
this discrepancy to any particular driver setting. An independent three
`ambiguous_instruction` rows (spatial 1, object 1/2) delivered unchanged prompts.
All ten remain in the archive but are invalid, not failures. Thus 96 slots =
74 scored + 10 invalid + 12 NC. No extra clean was selected by outcome.
Dynamics is static and active during settling: use the same source file/index
and seed, not the same settled pose. For usable actuator pairs require identical
first commands but different post-step states in addition to the application
hook and action replay. This is **not** a measurement of joint tracking error.

```bash
D=experiments/shared/codex-096-pi05-fixed-horizon-paired
python "$D/audit_fixed.py"                 # hashes, assets, clocks, replay receipts, pairs
python -m unittest discover -s "$D" -p 'test_*.py'
# To rerun MuJoCo, from the provisioned stack with repo root on PYTHONPATH:
CUDA_VISIBLE_DEVICES='' MUJOCO_GL=disable python "$D/audit_fixed.py" --physical
```

`replay_fixed.py --run RAW --out FRESH --suite SUITE` generated each CPU
receipt. `archive_fixed.py` converts the pinned private transport tar to the
public evidence directory. All 168 compressed trial and replay files are
unchanged. `index.json` retains the original runtime digests as lookup keys;
the absolute prefix of one path per runtime is redacted, so recomputing those
original runtime digests requires the private archive. The **public** index has
its own pinned digest. A local default audit checks the saved receipts; it
does not rerun simulation. `--physical` checks fresh replay against each saved
receipt, using the installed CPU physics stack. No checkpoint download needed.
## Outcome and process cards

`python experiments/shared/codex-096-pi05-fixed-horizon-paired/diagnose_fixed.py`
regenerates and checks [metrics](metrics.md) and [full cards](diagnostics.json)
from the public evidence, without model access. `--write` is for a fresh
output only. Every condition has its own card (including an NC-only card);
matched deltas use only rows with **both** outcomes observed. No pooled SR.

- Clean: 11/11 reached the goal and a first strict streak, but only 9/11
  remained strict at the end. In `libero_10-00-i29` the conjunction was lost;
  in `libero_10-01-i05` the goal remained true but the fingers were on the
  cabinet in all ten terminal frames. The same binary endpoint failure can
  therefore involve different behaviors. These are pilot examples, not evidence
  about architecture, or that an agent should keep acting after success.
- The 8 eligible ambiguity pairs went from 6/8 to 4/8 strict. This is a small
  within-task contrast, not a test that alternative interpretations are wrong.
  For blur, delay and action noise, one strict result per condition violated
  the unrelated-object motion limit. Do not advertise weak as an upper bound.
- Ticks are 1-based. `terminal_hold` is the start of the final strict window.
  `recovery` is the first goal tick after the last lapse when an earlier goal
  was lost and the final goal window is held. It does not imply intent. For
  movable pick/place targets only, `first_grasp` requires three consecutive
  bilateral ticks on the same object. `transport` requires 2 cm motion from
  that grasp pose, still bilateral and before full separation. `release` is
  the first zero-contact tick after a grasp, `regrasp` a new bilateral streak
  after release. These are exploratory contact proxies. No route or accidental
  drop labels are inferred. Their denominators are empty, not failed attempts.
- The weak rule uses root-body pose extrema at control ticks, not all physics
  substeps. It does not bound motion of fixtures or prove absence of damage.
  Wall time covers the control loop after settling and warmup. `policy_wait_s`
  is synchronous prediction time incl. queue reads. The clock table reports
  medians of within-episode quantities, not ratios of medians. Full-run and
  first-goal clocks remain separate. Timing is hardware/load dependent.
