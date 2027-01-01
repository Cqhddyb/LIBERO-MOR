# OpenVLA-OFT on the native dual-instruction panel: first admission pair

[Registration](../2027-01-01-codex-459-atlas-oft-native-pairs.md) · [Fixed transfer rule](../codex-449-atlas-oft-transfer/README.md) · [Panel](plan.json) · [Input witnesses](optics.json) · [Transport checks](transport459.py)

**Slots 0 and 1 are complete; 408 requests are unmeasured.** The original plan is an evaluator-only preview, not a release, a leaderboard row or a claim of OOD transfer. The 35 synthetic-input predictions in [455](../codex-455-rua-fixed-motor-parity/README.md) and the stopped service in [456](../codex-456-rua-physical-motor/README.md) are not attempts on these tasks. We block both service identities, all 35 old typed packets, and the four separate lift requests and their reset identities. We also check the 410 request keys against 2,050 positions in five other policy namespaces. A reserved position is **not** necessarily a completed episode.

## First two opposite instructions at one physical start

[Release log, step 08](../2027-01-01-codex-459-atlas-oft-native-pairs.md) · [Released evidence](pair.json) · [Reader](first459.py) · [Timeout supervision](deadline459.py)

This is one admission pair, **not** a score for the 12-request pilot or the 410-request panel. The fixed joint OpenVLA-OFT adapter has one declared normalization. No RUA planner made these decisions. The initial state and both raw RGB views of the first policy request matched across directions while the requested assignments differed. Each policy reset used 60500. Each of the 140 predictions delivered all eight 7-D action rows. Both 560-tick tapes passed separate-process replay under the corresponding goal.

Neither episode reached both placements or a stable target grasp. No confirmed strict completion means `strict20` is unobserved, not a failed retention opportunity. Two directions at a single start cannot establish a training, architecture, instruction or controller cause.

| Direction | Strict / tolerant | Stable target grips | Control wall s | Sim s | Blocked s | Relay round trips s | Worker s |
|---|---|---:|---:|---:|---:|---:|---:|
| `ap-br` | no / no | 0 | 43.770 | 28 | 32.704 | 18.257 | 9.546 |
| `ar-bp` | no / no | 0 | 42.503 | 28 | 31.777 | 17.514 | 8.764 |

At 20 Hz **lockstep**, the simulator pauses during requests. Blocked time includes transport, verification, recording and waiting, not just model execution. The relay and worker report durations from their own clocks inside these request windows; do not sum the columns or infer deployment Pace. Control time excludes initialization, reset and replay. Two service claims, two executions, two resets, 140 typed inputs and two replays reconcile to 148 unique entries. Both services exited normally.

Use Python 3.10+ with NumPy from the repository root:

```sh
python -I -B experiments/shared/codex-459-atlas-oft-native-pairs/first459.py
```

The reader rebuilds the public full kit (or accepts its verified directory as a positional argument), checks both assignments and the recorded process signals, and rebuilds clocks and model percentiles. The canonical document SHA-256 is `de14f4c7e2f9230a0f5a5c5ed2d9ee1ef65207224911a6a4900295857dbda03a`. Public verification checks consistency. It cannot re-attest the private endpoints or reconstruct sensor or action bytes. The original input, action and independent replay checks require the private records. Do not rerun either measured slot.

## Reproduce the pre-run roster locally

From the repository root, use Python 3.10+ and fresh output directories for the kit exports. The two offline readers need only the standard library. NumPy is required for the synthetic client tests. None of the commands opens a simulator, loads a model, or requests a device.

```sh
D=experiments/shared/codex-459-atlas-oft-native-pairs
python -B -I -S scripts/vla_diag_atlas_native_kit.py --part pilot --out native-pilot
python -B -I -S scripts/vla_diag_atlas_native_kit.py --part full --out native-full
python -B -I -S "$D/panel459.py" native-pilot native-full
python -B -I -S "$D/optics459.py" native-pilot
python -B -I "$D/test459.py"
```

- 205 starts on six workspaces, two opposite assignments per start, 180 distinct goal meanings. All tickets use full-kit indices. The six pilot pairs are at `0–1, 84–85, 174–175, 260–261, 330–331, 334–335`, not the first twelve full-kit entries. Never issue the pilot twice or count it on top of 410. The distinct OFT keys do not authorize resuming SmolVLA reservations.
- [257](../codex-257-atlas-policy-entry/README.md) recorded one incompatible renderer: four matched requests, then a front-image mismatch, seven unmeasured. The accepted SmolVLA pilot on a reference-class renderer and the separate [302 camera-only check](../codex-302-atlas-pi05-chunk/README.md) agree with the kit on all 12 resets and 24 image digests. This checks earlier evidence, not fresh hardware. The 302 policy lacked proprioception; **never reuse its complete packet for OFT**.

## Before any future real job

1. An evaluator must independently verify the pinned runtime, device permissions, full kit, assets, exact policy profile and permanent attempt history. Reserve the service and trial before starting them. `Transport` is a library, not a job launcher. The device check exposes separate Boolean diagnostics for the exact process list, device identity and >1,000 MiB post-load allocation, not other jobs' identifiers. It is **additional** to device leases, prelaunch idle checks, worker PID provenance and ongoing monitoring.
2. Check the measured 30-tick neutral reset, end state, actual raw RGB digests, seed and episode bytes on every trial. Only a trusted evaluator supplies `actual`. `Transport` also compares the **actual first encoded packet** to both camera commitments before the first prediction. No row flip at this native boundary. Use one fixed `libero_object_no_noops` normalization for all requests; never forward the label or evaluator fields.
3. The trusted host provides `exchange_once(key, blob)`, which must durably reserve the typed key and record the original bytes *before* sending, then store the unmodified reply. An in-memory set is not an issuing authority. The key is computed after the worker's float32 state conversion. Changing JSON formatting, slot numbers, host, or the last bits of a float64 that maps to the same float32 does not create a new request. Stop on any error; do not repeat unknown requests.
4. Use the existing [lockstep episode](../../../scripts/vla_diag_atlas_session.py) and one fresh `Transport` per trial. `finish(actual_commands)` requires every one of 70 × 8 native rows to match the simulator command tape, including the gripper. This equality does not prove physical equivalence. Separately reserve an independent, no-render CPU replay and verify full states, contacts, quality flags and clocks. Check the combined receipt with [the shared reader](../../../scripts/vla_diag_atlas_receipts.py) and `block=8`. Report signed wall-minus-simulation time and actual waits separately; this is not Pace.

## Checking the handoff between two processes

[Relay](relay459.py) · [Disconnected adversarial cases](test_relay459.py). From the repository root:

```sh
python -B -I -m unittest discover -s experiments/shared/codex-459-atlas-oft-native-pairs
```

The test uses an entirely artificial roster, pictures and responses. The host calls `Transport`, while a separately checked `Relay` frames one reset and 70 predictions, derives each typed key itself, and checks the first raw images. It records an exclusive claim before forwarding bytes, records the reply before delivery and compares the ordered requests and all 560 action rows to the host receipt. An interrupted or rejected exchange poisons that relay; a replacement relay with the same registry cannot send the same key again. The miniature disk test uses temporary synthetic claims only.

No public service or automatic release is supplied. Use a protected, stable, owner-only journal outside the repository; every issuer must use **the same** authoritative root and check all historical stores. The example does not authenticate a directory or substitute for a durable cluster-wide reservation service. A real operator must first reserve the job, worker and trial, enforce endpoint identity, resource checks and deadlines, and supply trusted bounded `request` and `deliver` operations. The relay cannot enforce an external callback's timeout or prove that physics executed. A measured worker round trip is part of host waiting, not an additional duration to add to it.

### Separate resources from service ownership

[Standby](standby459.py) observes two independently eligible endpoints under one policy. Only continuous, overlapping 120-second windows for the **same cards** qualify. Lost admission, stale or repeated samples, a changed policy, duplicate physical endpoints, non-exclusive or no-EGL render devices cannot qualify the pair. This is a passive filter, never a reservation. A separate trusted organizer must acquire and verify both actual leases, release unused leases, check the physical devices and supervise the deadlines even while a pipe is blocked.

[Lifecycle](tandem459.py) requires the same permanent journal as the relay. Two distinct service claims precede the respective spawns. A failed policy handshake or ownership check prevents the physical launch. Both endpoints must close cleanly before the organizer may finish either service receipt. An interrupted service is not restarted. [Synthetic tests](test_tandem459.py) do not use a GPU or call remote workers. The public callbacks are not a cluster driver or authorization to start a service.
