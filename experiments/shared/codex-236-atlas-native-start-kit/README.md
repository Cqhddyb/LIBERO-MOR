# Atlas Native: check the starting state before giving a task to a new policy

[Protocol](../2026-12-29-codex-236-atlas-native-start-kit.md) · [12-request pilot](pilot.json) · [410-request summary](full.json) · [Builder](../../../scripts/vla_diag_atlas_native_kit.py) · [Standalone admission](verify_native.py)

Use this kit for comparison to the **completed two-object, two-destination native panels**. It contains generated BDDL, evaluator metadata, exact input and physical-control commitments, and a standard-library checker. It does **not** contain model results, weights, images, actions, simulator assets or a policy runner. Do not mount the kit in an agent process. The controller and camera digests are evaluator checks, not model inputs.

| Scope | Requests | Starts | Distinct conjunctions | Files | External SHA-256 of `index.json` |
|---|---:|---:|---:|---:|---|
| Pilot | 12 | 6 | 6 | 26 | `4d9f7b34aef4aaa3ca81898fe29245f6f4458b402f61a39b50e492aa7424c672` |
| Full (includes pilot) | 410 | 205 | 180 | 822 | `a214d9c5ae1ff10519a9673b3e01998e5c733e87719a884a09604b8823936b35` |

The full set has 205 object graphs on six workspaces with 45 different target pairs. Requests by workspace: main 84, kitchen 90, living 86, study 70, coffee table 40 and floor 40. Opposite assignments share a physical start and two initial observations, but have different goals and BDDL. These are not 410 independent tasks. There are no new policy or simulator episodes.

## Build and check

From the repository root, Python 3.10+, standard library only. Use fresh directories. Add `--part pilot` for the small build and pass `pilot` to the audit.

```sh
D=experiments/shared/codex-236-atlas-native-start-kit
python -B -I -S scripts/vla_diag_atlas_native_kit.py --out native-tasks
python -B -I -S "$D/audit236.py" full native-tasks
python -B -I -S "$D/package236.py" --out native-tasks.zip
python -B -I -S -m unittest discover -s "$D"
```

To share the standalone kit, send the ZIP and keep its expected digest separately. SHA-256 of the full ZIP: `fcf0c6fdce8c1f0092b3738369aee1d00b706b6d89f6b815d27738a266e95061`. Pilot: `8b94e3a35ee8a0e10a38fd2909764b0dccb44d24f872d8dbc55927bf25f9316a`. Verify archive provenance before executing its code. The independent audit in this repository parses BDDL and cross-checks all 410 against each policy's source records. It does not reproduce simulation or inference.

From the directory containing a trusted unpacked full kit named `native-tasks`, even without this repository:

```sh
python -B -I -S native-tasks/verify_native.py native-tasks --pin a214d9c5ae1ff10519a9673b3e01998e5c733e87719a884a09604b8823936b35
```

This checks the **files only**, not new simulator inputs. `verified_inputs` and `score` remain null. Add `--observed my-run.json` to check the whole measured ledger, with one `{"request": request_id, "actual": measured}` per record in a JSON array. Keep logs outside the checked directory. Duplicate JSON keys, unknown requests, swapped goals, incomplete runs and different inputs are refused. Verification never assigns a model score.

## Host integration

Use a trusted copy of `verify_native.py`. Run `verify()` once before dispatch. Select a request by its stable `task.request_id`, not an ordinal from a different export. Reuse the native [reset protocol](../codex-031-atlas/native_reset.py) and [camera check](../../../scripts/vla_diag_atlas_admission.py) on the correct simulator stack. Use the actual seed and BDDL bytes, a single seeded reset, and 30 neutral `[0,0,0,0,0,0,-1]` ticks. Hash each flattened simulation state as little-endian float64 bytes after the step. Capture raw `agentview` and `robot0_eye_in_hand` RGB at 256×256, uint8, no multisampling, before orientation or policy preprocessing. Check simulator health and stability independently.

```python
from verify_native import verify, capture, admit

roster = verify(kit_directory, trusted_index_sha256)
record = roster[scheduled_request_id]
# These inputs must come from the actual simulator; never echo the reference digests.
measured = capture(episode_bytes, actual_seed, thirty_state_byte_strings, raw_camera_bytes)
instruction = admit(record, measured)  # raises before inference on any mismatch
# Forward only this instruction and the policy's authorized observations.
```

The gate checks a trusted host's evidence. It cannot authenticate a simulator from a hash or guarantee equivalent dynamics later. If rendering or state bytes differ, record the mismatch. Do not use the exact-input label, silently drop the trial, or retry a previously issued action. The reference comparison uses 560 action ticks at 20 Hz lockstep, not deployment Pace.

## Why a separate kit?

The broader [680-request catalog](../codex-231-atlas-joint-catalog/README.md) retains historical demonstrations. The [native snapshot](../codex-233-atlas-native-joint-coverage/README.md) identified different state hashes for all 330 complete four-workspace requests versus their historical controls. This kit binds the [330 new exact-state witnesses](../codex-234-atlas-native-reset-witness/README.md) and the existing [80 matched lower-workspace controls](../codex-189-atlas-low-robot-witness/README.md) to the native views. No old gate was relaxed. All 410 completed requests were retained, regardless of outcome. Geometry controllers did not consume the images. Physical feasibility does not establish RGB solvability, novelty relative to training, or coverage of the other 270 requests.
