# Codex-025 B2/B3 execution log

Date: 2026-12-23

This is an execution log only. It does not rewrite `EXPERIMENT_PLAN.md`, the frozen
denominators, sealed tasks 7--9, or any historical Stage 8 result.

## B2: RUA bridge pre-generation

- Simulator assets were restored on `5090-12` from the phase21 archive and the
  Codex-020 environment gate passed independently on GPUs 0--3.
- Three same-protocol pi0.5 quartet cells completed with exit code 0:
  `original_B`, `swapped_A`, and `swapped_B`.
- Each completed cell has both `record.json` and `actions.npz` under the isolated
  `phase21-gpu{1,2,3}` directories.
- `original_A` is still pending. Attempts on GPU 0 were rejected by the runner's
  idle-GPU guard because unrelated external training processes occupied all eight
  `5090-12` GPUs. No external process was terminated.
- The four-cell runtime directory is prepared at
  `/data/chenqihang/robodiag-006-dad45ee/codex-024-b2-runtime`; it will be used
  for CPU replay and `codex-022` bridge audit once `original_A` exists.
- Even after the bridge audit passes, this remains an interface/bridge audit with
  `formal_n=0`; it is not a real RUA capability score.

## B3: MolmoAct2-LIBERO

- `MolmoAct2-LIBERO` is the only currently eligible expansion checkpoint. RoVLA
  remains ineligible because no verified LIBERO fine-tuned checkpoint is available.
- The checkpoint download on `5090-14` was repaired: the incomplete tokenizer was
  resumed to its expected 11,983,605 bytes, and the watcher has started downloading
  the custom model code and weight files.
- The unified isolated policy worker now has a `molmoact2_libero` backend using the
  official continuous `predict_action` API, two RGB views, the 8D LIBERO proprio
  state, native chunk size 10, and a separate replan horizon. The patch is limited
  to the worker dispatch and does not change existing model adapters or results.
- Gate 0.3 and the 560-episode/Stage-7 Pace runs remain pending until all model
  shards are complete, hashes are verified, and the worker environment is checked.

## Evidence boundary

No B2 or B3 output has been added to the historical eight-model tables. No RUA
claim, Stage 9 run, or sealed-task access is authorized by this record.

## 2026-12-24T17:32:08+08:00 | Codex | Follow-up

See [024, step 06](2026-12-23-codex-024-b2-b3-parallel-preflight.md) for the completed bridge, 39 live agent pairs (both tracks at floor), the newly verified TBD-VLA checkpoint and both first-pass Gates. No historical table has been edited.

## 2026-12-24T20:09:39+08:00 | Codex | Execution complete

The original preflight blockers are resolved for B2 and B3. See [the 39 live agent pairs](codex-024-rua/README.md) and [the separate ten-policy release](codex-024-b3/README.md). All 27 aligned expansion shards finished; 1,432/1,432 additional trajectories passed exact CPU verification. The historical tables and Stage 8B/9 are unchanged.
