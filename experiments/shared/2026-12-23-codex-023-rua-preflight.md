# Codex 023: RUA preflight on 5090-14

Date: 2026-12-23

## Scope

This is a runtime and provenance preflight for the Stage 7 RUA path. It is not a
RUA capability evaluation and does not add any observation to a formal
denominator. Tasks 7--9 remain sealed.

## Completed checks

- `codex-022` bridge contract tests: `4/4 PASS`.
- 5090-14 runtime imports: Torch, MuJoCo, robosuite, robomimic, BDDL and the
  LIBERO wrapper all import successfully.
- LIBERO 5090 environment gate: deterministic reset state, deterministic camera
  images, renderer, asset hashes, zero-action step and package versions all
  pass.
- The real `codex-022/run22.py` runner reaches the `phase21` input gate. It no
  longer stops on missing Python packages, source modules or simulator setup.

## Blocking provenance

The runner must not proceed without the original same-provenance artifact:

`experiments/shared/codex-004/phase4-reference.npz`

The 5090-14 workspace has no `phase21` private reference archive, OpenPI
runtime/checkpoint, tokenizer, or the associated source archive. Public JSON
files were staged only for preflight (`sim_env_gate_5090.json`,
`oracle-0-0-drop.json`, and `pi05_gate_5090.json`). No public substitute was
used to bypass the gate.

Therefore the current status is `blocked_same_provenance_inputs`,
`formal_n=0`, with no live RUA score or capability claim.

## Checkpoint status

The `allenai/MolmoAct2-LIBERO` download was restarted with resumable transfer
and long read timeouts under:

`/data/chenqihang/vla-diag/checkpoints/MolmoAct2-LIBERO`

The download is still incomplete and has not passed shard-size or SHA-256
verification. It must not enter Gate 0.3 or the benchmark table until the full
checkpoint, adapter contract, CPU replay and sealed-task isolation are all
verified.

## Next action

Place the original private `phase4-reference.npz` and the matching OpenPI
runtime/checkpoint bundle in the private 5090-14 workspace. Re-run the device
gate, then `codex-022/run22.py`; only after the four cells finish and replay
passes may any RUA result be archived. No Stage 8B or Stage 9 run is authorized
by this preflight.
