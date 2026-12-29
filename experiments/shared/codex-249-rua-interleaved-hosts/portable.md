# Atlas Hybrid host preflight

Extract this ZIP to an empty directory. Use Python 3.10+ there. No model, MuJoCo, robot or remote service is involved. **Never send the calibration vectors to a robot.** The included command interface is normalized seven-channel Cartesian control, not a whole-body or joint-position controller.

```sh
# Standard library: verify published camera records, not your model.
python -B -I -S check_host.py
# Also exercise the two reference implementations. Requires NumPy.
python -B -I check_host.py --synthetic > reference-report.json
# Print the five calibration requests in signed-close convention.
python -B -I -S scripts/vla_diag_rua_gripper.py
# Optional: evaluate your disconnected codec, no NumPy needed.
python -B -I -S check_host.py --measurements my-writers.json
```

A command that detects altered files or a mismatch exits nonzero. A file checksum is an integrity check, not authentication; verify the ZIP digest separately. The synthetic report and the measured records have different denominators. Do not add them or interpret them as a single pass rate.

| Report key | Meaning |
|---|---|
| `measured_camera_pairs` | Archived fixed motions and measured overhead. Each arm's camera cost is already inside wall time. Separate development and transfer. No inference. |
| `hypothetical_role_errors` | Reusing the first reader's masked image for every reader. An offline counterexample, not an observed leak. |
| `reference_services` | Optional software tests with generated inputs: sequential camera access and interleaved host sessions. Not a parallel load test. |
| `supplied_writer_measurements` | Null unless a measurement file is supplied. A failing codec includes the writer, boundary and command. |
| `external_host_test`, `model_score` | Always null. No reference check can certify a user adapter or a model. |

## Your camera and control host

Save a Python file next to `check_host.py` and run that file with NumPy. Replace the reference factories with your trusted adapters. Do not import the host or hand a lease to an agent.

```python
from scripts.vla_diag_rua_camera_check import check_factory
from scripts.vla_diag_rua_interleaved import check_interleaved
from scripts.vla_diag_rua_hybrid import Hybrid
from scripts.vla_diag_rua_role_frames import RoleFrames

print(check_factory(RoleFrames, 'fanout'))
print(check_interleaved(RoleFrames, 'fanout', host_factory=Hybrid))
```

Use `separate` for per-role sensor calls and `fanout` for one shared capture with distinct publications. Camera factory signature: `(capture, publish, *, version, permissions)`. Create a fresh object for every episode. See `camera.md` for permissions, shape, clock and accounting. An independent host must support the `Hybrid` constructor, `submit`, `read`, `delegate`, `release`, and event and budget fields. In the interleaved check three hosts are live at the same time. One is replaced while the others still hold leases. Expect 160 correct reads, 80 publications, 92 commands, four hand-backs and 42 rejected operations per mode. A cache keyed only by logical slot fails on reset. A grant from another episode must never be accepted.

## Your disconnected writer codec

Record the five printed requests in order using the actual encoder and decoder on each writer. Include the seven-channel wire packets and the decoded command at backend ingress, both as 5 by 7 arrays. Do not reconstruct either array from expectations. Use JSON with `schema` copied from the printed probe and two objects `direct` and `skill`, each with fields `units`, `wire` and `backend`. The first six channels are unchanged. Wire units for the last channel are one of `signed_close` (-1 open through +1 closed), `closure` (0 open through 1 closed) or `openness` (0 closed through 1 open). The backend must be in signed-close units. This does not measure actual finger position. The optional measurement flag can also be combined with `--synthetic`.
