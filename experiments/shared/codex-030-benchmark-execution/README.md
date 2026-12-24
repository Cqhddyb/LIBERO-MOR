# Real-weight user-path acceptance (not a leaderboard run)

This is an example external policy, not a new checkpoint or a second independent team. The policy imports only LeRobot, Torch, NumPy and the standard library. It receives no environment seed, task identifier, simulator state, scores or privileged events. Its own generator is reset to 60500 every episode. The simulator still uses each manifest seed. The resulting scores are **not** interchangeable with native runs using a different RNG protocol.

From the repository root, on an idle GPU with the [self-service environment](../../../docs/vla_diag_quickstart.md) and the complete local `lerobot/smolvla_libero` checkpoint, including its processors and cached tokenizer:

```bash
export SMOLVLA_LIBERO=/path/to/checkpoint
A=experiments/shared/codex-030-benchmark-execution/smolvla_external.py
# POLICY_PY is the interpreter with LeRobot 0.4.4, GPU is a free device index.
python scripts/vla_diag.py check --adapter "$A" --worker-python "$POLICY_PY" --gpu "$GPU" --split core
# Allow the previous process to finish releasing CUDA; do not bypass the idle gate.
python scripts/vla_diag.py run --adapter "$A" --worker-python "$POLICY_PY" --gpu "$GPU" --split smoke --out new-smoke
python scripts/vla_diag.py verify --out new-smoke
# Only after acceptance; use a fresh directory, not the smoke output.
python scripts/vla_diag.py run --adapter "$A" --worker-python "$POLICY_PY" --gpu "$GPU" --split core --out new-core
python scripts/vla_diag.py verify --out new-core
```

To rebuild the **two-episode** published fixture without the model or simulator:

```bash
python scripts/vla_diag.py verify --out experiments/shared/codex-030-benchmark-execution/smoke
```

The fixture contains no images, raw actions or model weights. Verification rebuilds a card from a ledger and replay receipts; it is not another physics replay. Only the smoke pair is represented here. It cannot support claims about a population, architecture, training exposure or real-time pace.
