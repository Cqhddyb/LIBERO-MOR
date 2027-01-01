# Can control change hands without changing a native episode?

[Protocol and scope](../2027-01-02-codex-462-rua-native-pair-fidelity.md) · [Native source](../codex-459-atlas-oft-native-pairs/README.md) · [Plan](plan.json) · [Per-block receipts](routes.json.gz) · [Commitments](seal.json)

**Control can return without ever switching to direct execution.** On the same two recorded OpenVLA-OFT streams, every one of the 140 fully delegated blocks returned control. On 138 occasions the next block was delegated again. Twice, the return came at the end of the budget. Not one of the 140 returns led to a direct action. Alternating writers produced fewer returns (70) but 70 actual transitions to direct control, all scheduled. None was a new autonomous decision.

## Reproduce

From the repository root, Python 3.10+:

```sh
# Standard library only. Rebuild the public native catalog and audit the fixed receipts.
python -B -I -S scripts/vla_diag_rua.py example fidelity --text
# With NumPy: independent host reader; no model or simulator.
python -B -I scripts/vla_diag_rua_stream_audit.py --example --text
# With NumPy: launch real local lookup processes on synthetic observations and actions.
python -B -I scripts/vla_diag_rua_stream_audit.py --demo --text
```

Use `--out new.json` on the first command to export the verified event records without overwriting a file. The canonical JSON digest is `ee114e3c2b7d4edef24e15ab70b6a9e972fb5c9420efefd8263d69549b4e096c`. The two readers check **the archived evidence**, not raw images or commands. Only `--demo` starts processes, using synthetic data. No command loads a policy checkpoint, sends an inference request, renders, uses an SSH connection or repeats the original control/replay.

## Two directions, one start, 1,120 source ticks

| Scheduled route | Direct + skill ticks | Returns | Next direct / delegated again / no budget | RGB requests | Source reads + same-tick hits |
|---|---:|---:|---:|---:|---:|
| Direct | 1,120 + 0 | 0 | 0 / 0 / 0 | 280 | 280 + 0 |
| Fully delegated | 0 + 1,120 | 140 | 0 / 138 / 2 | 560 | 280 + 280 |
| Alternating, skill first | 560 + 560 | 70 | 70 / 0 / 0 | 420 | 280 + 140 |

Each source has 70 decisions × 8 normalized seven-channel float32 actions. Each route uses **one** [560-tick window](../../../scripts/vla_diag_rua_fixture.py), without restarting at 280. The original 280-tick bridge and its budget remain unchanged. The organizer verified the two raw cameras, text, model-facing proprioception, every response and applied-action commitment before lookup. The evaluator then checked every returned block and every acknowledged row against the native bytes. Across all three routes the 1,120 source ticks yielded 3,360 checked **byte-sink** deliveries with no differences. This is not evidence of 3,360 new physics ticks, identical re-rendering, three new policies or improved task performance.

All routes make exactly the same number of source image reads. Each delegation adds two read requests served by the same-tick cache. Source reads here refer to recorded bytes, **not independent renders**. The 120-second guard prevents hung local tests; elapsed time is not measured inference latency or a speedup. The source adapter already emitted only −1/0/+1 grip values. Continuous gripper preservation is covered separately by the synthetic 558 non-ternary samples and signed zeros across the midpoint, not by this pair.

## Use a different recorded motor

The [host API](../../../scripts/vla_diag_rua_stream_audit.py) is for a trusted evaluator with authorized native records, not untrusted participant code. Keep the worker data private. Use this profile only for 560 ticks with one fixed native width in 1–20 that divides 560. Evaluate unequal widths separately. For the older 280-tick profiles see [native motor parity](../codex-455-rua-fixed-motor-parity/README.md).

1. Authenticate the native actor, pre-register the request and qualify the first observation. Verify actual control and a separate replay before treating any tape as physically measured. Obtain an **independent** manifest: `episode` (unique trial digest), `ticks`, `width`, `instruction` (SHA-256 of UTF-8 text), `first_rgb` (SHA-256 of raw bottom-first 256×256×3 bytes for `agentview` and `robot0_eye_in_hand`), `packets` (ordered SHA-256s of original predict inputs) and `commands` (SHA-256 of the actually delivered little-endian float32 tape). Do not derive this manifest from the records under test.
2. With `scripts/` on the import path, call `stream = vla_diag_rua_stream_audit.prepare(manifest, text, exchanges)`. `exchanges` is an ordered iterable of original `(request_bytes, response_bytes)` pairs without reset or control messages. No post-hoc resizing, quantization or gripper recoding. The input adapter rejects repeated typed observations and incomplete or lossy blocks. `demo()` returns a synthetic triplet to illustrate the format.
3. Pin `stream.binding` and the worker and host versions outside the report. For each call to `collect(stream, reserve)`, the organizer's `reserve(route, binding)` must first claim the predeclared `(episode, route)` durably and exclusively, then return a callback that appends the closed trace. Refuse any spent, failed, interrupted or unknown entry. A temporary directory is **not** the durable registry. Only the trusted, fixed lookup helpers are run. They use recorded input bytes to select a recorded answer; this is not an online model, autonomous delegation or a sandbox.
4. `verify(report, expected_binding)` recounts all acknowledgements, handbacks and camera costs. Authenticate the report independently before using it. An accepted ledger checks consistency only; the original bytes, process isolation, clocks and the independent physical evidence remain the organizer's responsibility. Do not compare two agents until both pass the applicable transport tests under equal permissions and budgets.
