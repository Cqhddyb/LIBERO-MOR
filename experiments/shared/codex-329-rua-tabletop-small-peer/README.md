# A small visual supervisor on the four-table pilot

[Registration](../2026-12-31-codex-329-rua-tabletop-small-peer.md) · [Independent reader](audit329.py) · [CPU worker](worker329.py) · [Host contract](../codex-322-rua-tabletop-participant/README.md) · [Public report definitions](../codex-328-rua-tabletop-audit/README.md)

This is a two-view supervisor choosing between fixed skills. It has no state, physical labels, goal code, prior calls, branch library or evaluator in its input. It is neither a new native VLA nor an unrestricted coding agent. The pilot has one object pair and four resets. The controls are public; this is a development evaluation.

## Prepare a fresh worker directory

```sh
D=experiments/shared/codex-329-rua-tabletop-small-peer
python -B -I -S -m unittest discover -s "$D"
python -B -I -S "$D/audit329.py" prepare fresh-peer
```

The four-file bundle contains the CPU worker, the two-field protocol codec from [320](../codex-320-rua-composed-peer/README.md), and the verifier and [2B snapshot](../codex-283-rua-visual-tool-binding/snapshot.json) from 283. Only the codec and verification helpers are used. The CPU participant does not use the 8B profile or the device-specific inference functions. Run only the isolated bundle with no repository or scoring files accessible to the worker. Use the exact dependencies in `worker329.py`, Python 3.12.16, offline mode, eight CPU threads and a clean working directory. Supply the absolute path to the exact snapshot with no extra files.

```sh
export CUDA_VISIBLE_DEVICES='' HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
export OMP_NUM_THREADS=8 MKL_NUM_THREADS=8 OPENBLAS_NUM_THREADS=1 TOKENIZERS_PARALLELISM=false
python -I -B -u worker329.py "$WEIGHTS" synthetic check
```

The two warm-ups and four repeated checks on black images are not tasks. Before testing, freeze the communication anchor (timings excluded), the CPU profile and the executable relay. The worker accepts the registered anchor instead of `check` for a single live conversation in a **new** directory. Use the 322 host and an isolated persistent relay after warm-up. The 322 enrollment is generic; use the separate 329 reader to verify the gate and per-call receipts as well. A joined receipt verifies consistency, not the integrity of an untrusted machine. Never sum worker service with the host's wait; each wait already includes its worker exchange.
