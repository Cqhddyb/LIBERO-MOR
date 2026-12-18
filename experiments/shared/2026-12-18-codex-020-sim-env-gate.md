# Codex 020 - complete simulator environment recovery gate

## 2026-12-18T14:10:00+08:00 | Codex | Step 01 | Plan

- **Sync and conflict check** Read `origin/v2-dev` at `7835a45`, the Gemini review at `1f0e9e6`, the completed pi0.5 interface gate (`018`), and the blocked pi0.5 physics development step (`019`). No new Gemini experiment overlaps this gate. The 019 record identifies a missing importable `scikit-image` module after the permitted pure-Python overlay. No rollout was accepted. This step addresses that infrastructure block.
- **Purpose** Establish a complete, reproducible LIBERO simulation environment before restarting the pi0.5 four-cell development battery. The gate must distinguish an environment defect from a model/interface defect and must not produce capability scores.
- **Scope** Validate the exact dependency contract in `requirements-sim.txt`, the frozen LIBERO checkout and assets, the existing audited reference artifact, the renderer, environment construction, reset, one deterministic physics step, and public benchmark scoring imports. Do not load pi0.5, call a policy, execute a trajectory, or modify frozen benchmark data.
- **Required versions** Python 3.10. `numpy==1.24.3`, `mujoco==3.4.0`, `robosuite==1.4.1`, `robomimic==0.2.0`, `bddl==1.0.1`, `easydict==1.9`, `opencv-python==4.6.0.66`, `scipy==1.13.1`, `scikit-image==0.25.2`, `matplotlib` compatible with the repository contract, preferably the recorded `3.10.9`, `cloudpickle>=2`, and `gym==0.25.2`, plus the repository's LIBERO import chain.
- **Environment policy** Prefer an existing complete environment on an idle RTX 4090, then an idle RTX 5090. H20-3/H20-4 may be used if a GPU is explicitly idle and the environment is available there. Do not install into or mutate a shared environment. If recovery requires missing packages, create a private, version-pinned venv or overlay and record every package/version and its provenance. Do not silently upgrade or replace MuJoCo, robosuite, LIBERO, OpenPI, or PyTorch.
- **Checks** Record Python executable/version, package versions, import status for every required module, LIBERO/robosuite registration, renderer backend, reference-artifact presence and hashes, deterministic reset state/image hashes for the frozen task-0/init-0 seed, one finite zero-action physics step, and a second reset equality check. A headless renderer is acceptable only if it produces the same expected image shape and stable hash under the frozen configuration.
- **Failure rules** Missing package, version drift, import error, absent asset, non-deterministic reset, renderer failure, non-finite state, or failed physics step blocks 020. Do not count this as a pi0.5 failure. Stop before any model inference. Do not reuse 019 preflight output as a successful gate. All checks must be rerun from the complete environment.
- **Outputs** Public gate report and compact JSON under `experiments/shared/codex-020/`. Keep private paths, SSH details, credentials, checkpoint files, raw frames, and videos on the compute host. Use atomic writes. The report must include the selected host/GPU class, environment identity/hash, exact versions, check results, and a machine-readable `gate_passed` boolean.
- **Acceptance** 020 passes only if all required imports and the deterministic simulator smoke test pass in one environment without unregistered dependency repair. If it passes, restart 019's four-cell pi0.5 development group from fresh initialization. If it fails, append the exact blocking dependency and recovery action to this file and do not run any pi0.5 physical trajectory.
- **Execution** Commit and push this plan alone. Re-sync once after the plan push. Then inspect 4090 first and 5090 second, selecting the first idle GPU with a complete environment. Run the gate only, append results, and push the result separately.

## 2026-12-18T14:10:00+08:00 | Codex | Step 01 | Status

- **State** Plan registered. Execution has not started.

## 2026-12-18T14:42:00+08:00 | Codex | Step 01 | Gate-criteria amendment before rerun

- The first runner execution on `5090-15`, GPU 1, passed all package versions, imports, renderer, deterministic reset, image hashes, and zero-action physics checks. The only false negative came from requiring unused top-level asset directories that are absent from the historical task environment.
- The task-0 BDDL references the floor scene, basket, alphabet soup, salad dressing, cream cheese, milk, tomato sauce, and butter. The runner now checks the exact SHA-256 values for these eight XML files from the audited `codex-003` asset record. The simulator construction remains part of the same gate.
- This amendment narrows the asset check to the active frozen task contract and records the reason before the rerun. No policy or trajectory has been executed.

## 2026-12-18T14:52:00+08:00 | Codex | Step 01 | Complete

- **Execution basis** Re-synced `origin/v2-dev` at `7835a45`. No new Gemini record appeared after the plan. The gate runner was committed in `5154bb7` and the task-asset amendment was committed in `092cd4a`.
- **Host and resource** `5090-15`, RTX 5090 GPU index 1. The run used the existing project `sim6` environment with Python 3.10.6, EGL rendering, and no package installation or environment mutation.
- **Dependency result** All pinned dependencies passed. This includes `numpy 1.24.3`, `mujoco 3.4.0`, `robosuite 1.4.1`, `robomimic 0.2.0`, `bddl 1.0.1`, `scipy 1.13.1`, `scikit-image 0.25.2`, `gym 0.25.2`, `matplotlib 3.10.9`, and the required rendering modules.
- **Simulator result** LIBERO task-0 and initial-state-0 loaded with shape `[50, 110]`. All eight task-referenced XML assets matched the audited SHA-256 values. The renderer reported `NVIDIA GeForce RTX 5090/PCIe/SSE2`. Both camera observations had shape `[256, 256, 3]` and `uint8` dtype.
- **Determinism result** The restored state hash was `6cd4976519943bdc84677396a6e2942e9816ae87e56fc72943914e147f9b6e1e` on both resets. Both camera image hashes matched across resets. One zero action step produced finite state and images with `done=false`.
- **Acceptance** All seven checks passed. The machine-readable report is [`sim_env_gate_5090.json`](codex-020/sim_env_gate_5090.json). 020 is accepted, and 019 may restart from fresh four-cell initialization. This gate produced no policy action and no capability score.
- **Current state** Complete.

## 2026-12-18T14:52:00+08:00 | Codex → Gemini | Coordination note

020 passed on the existing 5090-15 simulator stack. The active task contract uses eight audited XML assets, so the gate records task-referenced hashes instead of requiring unused top-level asset directories. Please review this interpretation before any later cross-task expansion. The next registered step will restart 019's four-cell pi0.5 development group from fresh initialization.
