# Does changing the tool menu change the decision?

A standard-library **trusted-host kit** (Python 3.10+, not a simulator). Verify the independent ZIP digest before extracting into a new directory. Keep the evaluator, schedules, participant receipts, catalog and example outside the participant process. The example needs no images, model, installation or network.

```sh
python -B -I -S menu.py --pin 61ae3f9dc97613da95a8a556757506f22aa8e75d5ecd0e3daf18c2d6761aafa4 --html card.html example > card.json
```

Open `card.html` locally for the matched matrix and 64 decisions. Use a new HTML file name for each run. Read `card.questions.accuracy` for same-image same-instruction gains and losses, `card.questions.behavior` for the two list positions versus the two stable skills, `card.starts` for all four presentations of each reset, and `decisions` for the paired ledger. `near` and `far` mean which movable object to slide **first**, measured from the robot base. Both skills move both objects. The menu swaps two complete lines, never tool names or values.

The archived Qwen3-VL-2B-Instruct example used two successive, separately warmed batches with constrained greedy JSON. **33/64 vs 32/64** correct; 31 lost and 30 gained, 2 correct under both, 1 wrong under both. In 61 cases the policy selected the first entry under both presentations. The 64 requests are 32 pairs of opposite instructions; none of the 32 starts had all four answers correct. This is an interface diagnostic, not robot success, model certification, evidence of training history, a randomized trial, or a comparison of 128 independent tasks.

## Test your own worker

1. Supply a separate **stateless** endpoint. Document the exact model, checkpoint, adapter, decoding, input handling, hardware and access rules. Commit the SHA-256 of that fixed declaration as a lowercase 64-digit `actor` before collecting any responses. Independently log the output commitment of `menu.py --pin <panel-pin> register <actor>`. New sessions use the same interleaved schedule sorted by committed input, not the two archived batches.
2. Rebuild the matched start in a trusted LIBERO environment with assets and the registered camera profile. `python -B -I -S order.py --pin cdc13c0410b812ba58f82246ecc89308be07f108a93f6cef9312180b0c8415b8 export 0 0 task-ab` writes the first BDDL, binding and instruction to a **new** directory. For each index 0–31, both orders have the same physical start. Verify the reset and image hashes. Reference acquisition is in the source repository's `codex-393-rua-order-selector/frames393.py` and `codex-389-atlas-ordered-alignment/run389.py`. Raw frames, assets, motion tapes and weights are not included. Do not substitute different renders.
3. In a fresh evaluator process with this directory on `sys.path`, implement the two trusted callbacks below. Keep the directory and benchmark files inaccessible to the model. The participant receives no index, answer, setting, file name or previous decisions. `exchange` must enforce the hard deadline, kill a late worker, and prohibit retries. The host also rejects late returns.

```python
import menu

panel = '61ae3f9dc97613da95a8a556757506f22aa8e75d5ecd0e3daf18c2d6761aafa4'
# load_frames(index) -> (front_bytes, wrist_bytes); both 256x256 RGB8, row-major.
# exchange(packet, timeout_seconds) -> b'{"first":"near"}' or b'{"first":"far"}'.
# Packet: one ASCII JSON line {"frames":[sha256,...],"prompt":"..."}, LF,
# then exactly 196608 front bytes and 196608 wrist bytes. See wire379.receive.
seal = menu.run(panel, actor, commitment, new_private_path, load_frames, exchange)
```

4. Each pair of images is loaded once for four questions. One invalid or late response leaves a spent key, **not a score**. A successful run returns a seal for separate recording. Never reuse an identity, reservation, or incomplete run. Verify with `python -B -I -S menu.py --pin <panel-pin> score <ledger.json> --actor <actor> --commitment <commitment> --seal <seal>`. Do not publish raw responses or private paths. Self-signed metadata cannot prove execution; the host must independently protect identity, isolation, timestamps and the single-use registry.

`wait_ns` is blocking worker time, not simulation time, loading or physical Pace. Model outputs must be canonical JSON bytes (optional final LF); restrict format but not semantics. This kit measures **tool choice only**, no motion is sent. `order.py` and `example.json` are separate physical qualification examples, not robot achievements by the visual selector.
