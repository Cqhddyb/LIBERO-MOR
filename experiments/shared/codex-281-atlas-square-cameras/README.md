# Same reset and both camera inputs for four distinct assignments

[Protocol and dispatch log](../2026-12-30-codex-281-atlas-square-cameras.md) · [Summary](summary.json) · [First 16](pilot.json.gz) · [Remaining 588](rest.json.gz) · [Connecting a new host / 中文](portable.md) · [Archive lock](archive.json)

**151/151 starts passed on this software profile.** Each instruction was
loaded and reset separately. Across all four instructions at each start, the
physics matched [both reference resets](../codex-264-atlas-tabletop-sorting/README.md).
The two cameras produced identical data for different instructions, not just
for repeated reads of the same instruction. Different starts had different
front images. These checks remove one possible confound at handover: a camera
or physics change when the user asks for a different destination. They do not
test whether the policy looks at the images.

| Existing surface | Starts with all four assignments | Requests | Requests for goals absent from the earlier measured inventory |
|---|---:|---:|---:|
| Main | 41 / 41 | 164 | 36 |
| Kitchen | 41 / 41 | 164 | 37 |
| Living room | 32 / 32 | 128 | 24 |
| Study | 37 / 37 | 148 | 25 |
| Total | 151 / 151 | 604 | 122 |

The population was selected by [four successful geometry controls](../codex-270-atlas-destination-square/README.md).
Of 172 distinct grounded predicate sets, 116 have four surfaces and 28 each
have two or three. **38** were not measured in [262](../codex-262-atlas-placement-inventory/README.md).
These are not new room assets, held-out training concepts or policy trials.

* Each request: 30 neutral 20 Hz steps followed by two complete reads without
  advancing physics. Each of 1,208 camera observations had a byte-identical
  repeat, including RGB, positive metric depth, intrinsics, optical pose,
  end-effector pose and fingers. The largest algebraic projection round trip
  was 5.116e-13 pixels. This does not estimate real camera calibration error.
* Front-view minima for target A, target B, tray, basket, bystander cup were
  **168, 166, 4,760, 4,349 and 1,734 pixels**. Admission required 86 per
  target and receiver. No wrist area floor. Ownership stayed evaluator-only;
  private arrays were read back and checked before publishing digests.
* This is the [software sensor](../../../scripts/vla_diag_atlas_rgbd.py),
  not a substitute for NVIDIA camera admission. It does not certify any
  submitted model, subsequent observation, control timing or success rate.

## Recount and integrate

Run from the repository root with Python 3.10+. The first two commands use
only the standard library and never load an environment. To rebuild the
standalone bundle, supply the [original 272 ZIP](../codex-272-atlas-square-scorecard/README.md#reproduce-the-release)
and choose a fresh output file.

```sh
D=experiments/shared/codex-281-atlas-square-cameras
python -B -I -S "$D/audit281.py"
python -B -I -S -m unittest discover -s "$D" -p test_reader281.py
python -B -I -S "$D/bundle281.py" Atlas-Destination-Square-272.zip Atlas-Square-Cameras-281.zip
```

Archive SHA-256 `79f37a79a17e78f57223b6e052895890966350d974a66b78fe4830775f5ac5f1`
(1,220 files, 2,507,754 bytes). From a fresh extraction: `python -B -I -S check.py --kit kit`.
Test one complete group with `--probe` before a long run. Equal but wrong
views would satisfy a within-group equality check. The new reader rejects them
against the independently measured reference, then optionally runs the
unchanged 272 event checker on the full file.
