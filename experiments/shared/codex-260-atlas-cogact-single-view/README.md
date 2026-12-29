# One raw front view, one unchanged continuous command stream

[Registration](../2026-12-29-codex-260-atlas-cogact-single-view.md) · [Checkpoint manifest](media.json) · [Offline entry](entry.json) · [External adapter](cogact_external.py) · [Transport fixture](transport.json)

**No policy score.** The adapter is a candidate for the [same 410 Atlas requests](../codex-236-atlas-native-start-kit/README.md), not a new row of results. The 12 pilot requests occur inside those 410. The preview excludes 1,230 keys for three other policy identities, including unexecuted slots. It issues no grants.

The host must still check the physical start and **both** original unrotated images. The worker should receive **only one** image and the instruction. A host that checks both cameras and a worker that consumes both are different things. Do not fabricate wrist bytes to pass a two-camera receipt checker. Do not award or deduct wrist/proprioception points. A full episode uses 35 calls × 16 commands = 560 ticks at 20 Hz lockstep; real time is not fixed by this equation.

## Recount without model access

Run from the repository root on Python 3.10+. The entry check is standard library only. The transport and tests also need NumPy.

```sh
D=experiments/shared/codex-260-atlas-cogact-single-view
python -B -I -S "$D/entry260.py"
python -B -I "$D/transport260.py"
python -B -I "$D/test_single_view260.py"
```

The [fixture](transport260.py) sends the same synthetic input stream twice through the production JSON + raw RGB subprocess protocol. It changes host role, grant, wrist pixels and state; neither role nor auxiliary fields should cross the process boundary. A numerical stub, **not CogACT**, checks orientation and returns weak signed gripper commands including both zero encodings. The host deliberately leaves a stale command before the second reset. Both runs must yield identical packets and queued commands. This exercises the codec and reset, not a live router, physical actuator, learned skill, or handback. Never count these as simulator episodes.

## Are both roles seeing the same input after preprocessing?

Run `python -B -I -S experiments/shared/codex-260-atlas-cogact-single-view/read_inputs260.py` for a standard-library check of the [fixed inputs](input-plan.json) and [observations](inputs.json). This reconstructs the expected wire bytes and rotated frames but **does not regenerate the tokenizer or image tensors**. With NumPy, `preprocess260.py` checks the paired contrasts. See `host_packets()` and `prepare()` there for the original measurement boundary.

| Change only | What should match? | Actual comparison |
|---|---|---|
| Writer and disallowed metadata, including wrist view and robot state | Packet, rotated RGB, tokens and both pixel formats | 4/4 matched |
| `left` versus `right` | Pixels, not token IDs | 4/4 matched that pattern |
| Blue channel of an asymmetric RGB ramp | Tokens, not float32 or BF16 pixels | 4/4 matched that pattern |

These are overlapping comparisons on **eight synthetic inputs**. Each real local tokenizer sequence had 47 entries, one image marker at zero-based position 31, and retained the literal instruction. The image step used the original class method with a minimal processor context, not an instantiated model. The CPU tensors were 1×3×336×336 with the expected corner signs after a single rotation. No camera was rendered. Identical inputs do not establish equal actions, grounding or physical success. This is not a learned Direct versus Hybrid comparison.

## Reuse for a delegated skill

Use [FrontSkillWire](../../../scripts/vla_diag_rua_skill_wire.py) for a contiguous, fixed-duration front-only allocation with no preemption. In an existing trusted host, pass the actual bytes written, the raw frame, the received float32 block and the independently logged commands sent to the simulator. Do not reconstruct a supposedly transmitted packet from the spec after a run. Import from `scripts/`:

```python
from vla_diag_rua_skill_wire import FrontSkillWire, compare_matched

trace = FrontSkillWire(instruction, expected_front_sha256, horizon=16, ticks=560)
for packet, rgb, response in exchanges:
    trace.send(packet, rgb)
    trace.receive(response)
receipt = trace.finish(applied_commands)
comparison = compare_matched(reference_receipt, receipt)
```

Hold controller identity, reset state, seed, observations and budget fixed externally. Different inputs leave conditional command equivalence **unknown**, not false. Equal action bytes do not prove equal states or success. For partial chunks use the [handoff control](../codex-160-rua-midchunk-handoff/README.md); audit callback identity and remaining budget [separately](../codex-259-rua-handback-obligations/README.md).

## Model boundary

An independently admitted offline worker needs `DB_COGACT_LIBERO` (inference files listed in `media.json`) and `DB_COGACT_SOURCE` (root containing the pinned Dexbotic package), both absolute real paths. Set `HF_HUB_OFFLINE=1` and `TRANSFORMERS_OFFLINE=1`. Do not install or download from the adapter. The checkpoint identity covers the file names, lengths and SHA-256 values including tokenizer, index, normalization and four tensor shards. The source pin includes `dexbotic/exp/utils.py`, imported by both builders. An earlier 81-file preview missed that dependency and failed before any inference. Its adapter ID and unissued preview are retired. A tensor index check is not proof of a successful model load. The worker checks load diagnostics separately. Code and weights are not distributed here.

The [baseline adapter](../../../libero/libero/benchmark/models/dexbotic_cogact_adapter.py) uses a single 180° image rotation and a signed native gripper. Upstream `inference_action` already denormalizes the 16×7 block using the default statistics. The external policy clips only the first six dimensions, without applying another normalization, sign threshold or OXE inversion. A changed model or backend needs a new identity and a fresh check; never rerun an issued trial under another nickname.

## Single-view evidence check

```sh
python -B -I -S scripts/vla_diag_atlas_native_kit.py --part pilot --out new-pilot
python -B -I -S experiments/shared/codex-260-atlas-cogact-single-view/receipt260.py new-pilot
```

This only verifies the roster. A future **complete** pilot must also supply `--receipts FILE --expected EXTERNAL_PIN`, using the independent commitment of its canonical JSON. The [offline reader](receipt260.py) checks host cameras, the declared wire subset, action and state commitments, event flags and clock counts. The original evaluator must check real packets against frame bytes and replay the actual commands; hashes alone cannot prove this. These checks are not a dispatch tool.

## Check the serialized model before reserving an accelerator

The [header inspection](headers.json) covers 844 BF16 tensors in four shards. It checks the input vocabulary and output width, 28 language layers, 24 vision layers, the two-stage projector, and the shapes in the 12-block action head. The seven-channel output and 17 position entries are consistent with the registered configuration (16 commands plus one extra position). **This cannot establish what action the model will send.** The checker describes this archive layout, not a fresh model construction. It does not establish correct key remapping, execution dtype, usable device memory or that the policy will consume the intended inputs.

With the same local, regular checkpoint files, Python 3.10+ and no external libraries:

```sh
D=experiments/shared/codex-260-atlas-cogact-single-view
python -B -I -S "$D/headers260.py" "$CHECKPOINT"
# Without the checkpoint: synthetic malformed-header tests and the expected shape inventory only.
python -B -I -S "$D/test_headers260.py"
```

The reader uses the config, index, file sizes and 116,312 bytes of length prefixes and headers. It checks that every tensor occupies the advertised interval, including the last byte of each shard. The intervals describe 16,046,414,350 payload bytes; **the probe does not read those bytes**. A changed value with the same header will escape it. Keep the adapter's full-file hashes before loading, and separately require a successful load and actual finite action responses. The checkpoint is not included.

## Check the first action response, not just the inputs

[Action panel](action-plan.json) · [Read-only checker](actions260.py). **No hardware run or action result is included.** Neither command starts the model. The first needs Python 3.10+ and the standard library. The host check also needs NumPy and the existing host dependencies.

```sh
D=experiments/shared/codex-260-atlas-cogact-single-view
python -B -I -S "$D/actions260.py"
python -B -I "$D/actions260.py" --check-host
```

The same four front-camera and text pairs appear twice, always direct then delegated. The roles and withheld channels must not enter the packet. The worker resets for **each** first-block question, not just when the role changes. One full transcript consists of the model's initial handshake and eight ordered reset/response pairs. Every chunk must be the original 16×7 signed float32 block. A gripper sign change counts even at the last tick. Signed zero affects byte equality but not numeric error. A reply that does not vary with text or image is recorded as such rather than discarded.

For a separately authorized run, the trusted host must verify the original weight files, source, worker, actual device and exclusive use before inference. Keep one request outstanding at a time. Log bytes as actually transmitted, not as later regenerated. Call `actions260.inspect(sent_bytes, raw_stdout, elapsed_ns=elapsed_ns)` on a complete local record; measure elapsed time around the **entire** worker session, including loading. The eight `ms` values are worker-side prediction intervals already inside that duration. Do not add the two clocks. A malformed, missing or excess reply invalidates the panel. Keep the original attempt; never submit another request to fill in the record.

The process protocol has ordered lines but no reply IDs. The checker cannot prove their origin or detect every reassignment by the recorder. `hardware_verified` and `score` remain `null`; equality alone does not show that a real model ran. A role discrepancy blocks equivalence but does not identify which input or run-order effect caused it. The other axes test response variation, not task understanding, real-time behavior or interaction with an actual supervisor.
