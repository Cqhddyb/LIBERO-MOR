# One stateless participant for both returns

[Registration](../2026-12-31-codex-320-rua-composed-peer.md) · [Bundle and auditor](peer320.py) · [Synthetic tests](test_peer320.py) · [Bridge](../codex-316-rua-composed-live/README.md)

**This is not a new model result.** The earlier 8B workers accepted either the original pair of tool fields or a first-return selection. The new peer accepts `selection` and `second_to_basket`. It cannot take the old `retry_first` shortcut. A real enrollment still requires a new communication gate on the enrolled machine. Never present a transformed old gate as a measurement.

```sh
D=experiments/shared/codex-320-rua-composed-peer
python -B -I -S "$D/peer320.py"
python -B -I -S -m unittest discover -s "$D"
# Optional: write three files to a new private directory, without loading a model.
python -B -I -S "$D/peer320.py" --prepare "$NEW_PRIVATE_DIRECTORY"
```

Only the generated `worker320.py`, `infer283.py` and the checkpoint manifest `snapshot.json` go into the participant runtime. No weights, images, control traces, answer keys or evaluator source ship in the bundle. The generated script uses the frozen 300 worker with a field allow-list change and the 316 transport: no unsolicited hello on stdout. The supervisor launcher must enforce device allocation, isolation, parent authentication, runtime and checkpoint integrity outside this stream. A subprocess alone is not a sandbox.

**Device qualification, not performed by the commands above.** A trusted launcher runs the worker with the private checkpoint directory, a new receipt directory and `check` for the synthetic communication probe. Verify the resulting record with `peer320.gate`. During live evaluation use a separate fresh receipt directory and the independently pinned expected communication digest instead of `check`. Startup must succeed before any task can be considered valid. The participant digest for the 316 bridge is `pin(peer320.identity())`; freeze the actual launcher bytes separately. Never expose the launcher paths or the internal enrollment data in a model question.

**After a serial run:** require an independently accepted physical ledger, a verified bridge identity and log, a clean worker exit and a separately committed worker-log hash. `peer320.audit(rows, events, config, record, path, seal)` then binds each model receipt to its exact inner question and response in order. Repeated inputs must produce identical non-time fields; each is still a separate paid call. A tie is `INVALID`. Do not retry, correct a wrong second destination or sum nested clocks. `model_service_within_exchange_ns` includes preprocessing and transfers; it is not pure accelerator time. It is contained in inner exchange time, which is contained in host blocking time. No counterfactual path is consulted.
