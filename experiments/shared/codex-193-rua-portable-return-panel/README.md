# Check a supervisor on your own skill returns

A skill can return normally even if the robot failed. Give the supervisor the **same request after two different executions**: one physically successful, one unsuccessful. Does it accept the first and reject the second? Neither result should come from the supervisor itself.

## Try the interface without a GPU

Run from the repository root with Python 3.10+ (standard library only). Use unused output directories. No simulator, model weights, network access or archived robot data are needed for this example.

```sh
D=experiments/shared/codex-193-rua-portable-return-panel
CHECK=scripts/vla_diag_rua_return_custom.py
PIN=$(python "$CHECK" demo toy-panel)
python "$CHECK" run toy-panel --pin "$PIN" --out toy-run --worker python -I -u "$D/colour193.py"
python "$CHECK" score toy-panel --pin "$PIN" --answers toy-run/answers.json
```

The two fronts in this toy panel are solid green and red. The [example](colour193.py) knows that convention. It is a wiring test, **not a trained policy**. The [constant worker](../codex-192-rua-learned-return-check/example192.py) shows why a balanced 50% can still mean zero useful pairs.

On Windows PowerShell the same test is:

```powershell
$check = 'scripts/vla_diag_rua_return_custom.py'
$demo = 'experiments/shared/codex-193-rua-portable-return-panel/colour193.py'
$pin = python -B $check demo toy-panel
python -B $check run toy-panel --pin $pin --out toy-run --worker python -I -u $demo
python -B $check score toy-panel --pin $pin --answers toy-run/answers.json
```

## Replace the material and the worker

1. Use `toy-panel/pairs.json` as a format example. Supply a fresh directory containing `pairs.json` and the RGB files. Replace both halves of every pair, not only the successful side. For a real evaluation lock the source universe, sample selection and image processing **before** running the supervisor. Report exclusions and counts of distinct starts separately. The CLI checks the supplied subset, not selection bias.
2. Run `python scripts/vla_diag_rua_return_custom.py freeze MY_PANEL` and save the printed digest independently. Use this digest as `--pin`. Never regenerate it to bypass a changed file. Keep the raw trajectories and independent judge reports outside the worker.
3. Replace the example command after `--worker` with your trusted stateless decision process. The host sends **only** a single JSON line per distinct question: `text` and `rgb`. The latter is base64 of two concatenated upright uint8 RGB arrays, front then wrist, each 256 × 256 × 3 in row-major order. Return one flushed JSON line with `question` (the hex digest defined in the example) and `answer` (`ACCEPT` or `REJECT`). Do not send logs to stdout. Use isolated processes or containers with no evaluator or file access for untrusted submissions; this launcher itself is not a sandbox.
4. Read `card.json`. `all.correct_both_orders` counts pairs where **both** outcomes are identified in **both** final menu orders. Also inspect false accepts, false rejects, invalid responses, order switches and agreement with the identical-text gray control. Gray replies are reused by exact input digest; they are not new independent trials. `score` rechecks the binding of the complete answer set; it cannot authenticate the responding model or its measured time. Never resubmit a pending or unresolved question.

### Host manifest (`rua-own-returns-v1`)

The root is `{"schema":"rua-own-returns-v1","pairs":[[record,record],...]}`. No field below is sent as a label. The evaluator takes the common instruction to form the visible question.

| Field in each record | Required evidence |
|---|---|
| `handover`, `instruction`, `horizon` | Same SHA-256 of the physical start and camera handover, same instruction and same physical tick limit for both trials. |
| `motion` | Distinct SHA-256 of the independent physical receipt, including the actual command and state streams. Never the model's own declaration. |
| `rgb` | List of SHA-256 digests of raw front and wrist images at the final tick. Put each in `DIGEST.rgb` in the panel directory. No arbitrary paths, PNG headers or evaluator overlays. |
| `window` | Ten digits in time order for the requested placement. At each tick add 1 if the goal predicate holds and 2 for direct support contact. |
| `contact_ticks`, `target_released` | Number of final ten ticks with finger contact on any monitored object; whether the target was free of finger contact throughout that window. |
| `strict_first` | One-based end of the first ten-tick goal streak with zero monitored finger contact; `null` if none. |

A clear positive has ten `3`s, no finger contact, a released target and a recorded strict completion. A clear negative never achieved strict completion and has no true goal predicate in the last window. Every pair needs one of each. Ambiguous outcomes, repeated physical requests, repeated visible endpoints under one instruction and the reserved gray control in either camera are rejected. Count contact ticks by union, not by summing per-object totals. Do not guess the union when contacts may overlap. A terminal image may be insufficient to infer contact, support, depth or the preceding ten ticks. This tests **conditional acceptance on clear returns**, not success prevalence, recovery actions, autonomous delegation, or a real-time deadline. The host checks consistency of user-supplied evidence; it does not replay your simulator.

## Did the portable interface preserve a real evaluation?

The [round-trip check](import193.py) reconstructs the user manifest from 48 independently replayed motions, not from the observer's answers. There were 38 endpoints without monitored finger contact and ten with only one contacted body. No unknown intersections were imputed. The original local image bytes produced exactly the same 122 question and packet digests as the [fixed return panel](../codex-192-rua-learned-return-check/README.md). Reversing the order of the **stored replies** produced the same global metrics, including 4/24 fully correct pairs, and the same total host wait. This is one test of the interface on existing data, not a second experiment on the model.

```sh
# Only the standalone interface, in a Python environment with no site packages:
python -B -S -m unittest discover -s experiments/shared/codex-193-rua-portable-return-panel -p test_custom193.py
# Optional historical check (NumPy, Pillow, repository checkout):
python experiments/shared/codex-193-rua-portable-return-panel/import193.py
```

The second command verifies [the public receipt](roundtrip.json) against the physical records, image digests, packet commitments and response logs. It does not claim to recover private RGB bytes from hashes. Neither command requires model inference.
