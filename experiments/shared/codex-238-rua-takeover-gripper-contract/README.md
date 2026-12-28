# A valid hand-back can hide a wrong gripper command

[Registration and timing amendment](../2026-12-29-codex-238-rua-takeover-gripper-contract.md) · [Fixed roster](plan.json) · [Pilot](pilot.json) · [Remainder](rest.json.gz) · [Diagnostic card](card.json) · [Offline adapter check](../../../scripts/vla_diag_rua_gripper.py)

**Every final placement still passed.** On all 16 transfer routes where the original release was blocked, a gripper unit mismatch delayed the first strict placement by 21–23 ticks (1.05–1.15 simulated seconds). Not one of these trials had enough time left to check a further 20 ticks. If we reported only final success or grant returns we would miss the fault.

## Check your adapter before running physical trials

Use a **disconnected** software adapter with no robot or simulator attached. These are calibration vectors, not robot commands. From the repository root, Python 3.10+, standard library only:

```sh
python -I -S scripts/vla_diag_rua_gripper.py
python -I -S scripts/vla_diag_rua_gripper.py --measurements my-codec.json
```

The first command prints five requests in canonical signed-close units, `-1` fully open through `+1` fully closed. Pass the same requests through each writer. Save a JSON object with `schema` from the first command and two entries `direct` and `skill`. Each entry has exactly `units` (the declared wire convention), `wire` (the five measured encoded vectors) and `backend` (the five decoded vectors in signed units). Both arrays must be 5×7, in order. Do not synthesize measured values from the expected formula. The check applies to normalized seven-axis OSC **commands**, not measured finger separation or full-body joint positions.

| Wire units | Gripper encoding for signed command g | Expected values for the five probes |
|---|---|---|
| `signed_close` | g | −1, −0.5, 0, 0.5, 1 |
| `closure` | (1 + g) / 2 | 0, 0.25, 0.5, 0.75, 1 |
| `openness` | (1 − g) / 2 | 1, 0.75, 0.5, 0.25, 0 |

All probes use distinct, exactly representable arm coordinates. An encoder and decoder can cancel each other's wrong convention. Inspect both boundaries. Nonzero exit means a mismatch or invalid evidence. This small check cannot verify all real actions; compare the physical command stream at runtime as well.

## Simulation control and evidence

Reuse only the 40 RETRY leaves from the [original reconstruction](../codex-139-rua-clean-rebuild/README.md). Two delegated intervals cover ticks 1–140 and 141–240. In the blocked condition the evaluator intercepts the original release at 221–240. On direct hand-back the writer requests 20 stationary OPEN commands. Only here, an **injected** error sends closure `0` to a backend expecting signed `−1`. There is no clipping or out-of-range value. The last delegated interval, 261–280, reuses the recorded retreat requests. The same initial state, six arm channels, other gripper commands, and 20 Hz lockstep budget apply in each pair. This differs from [changing arm precision under feedback](../codex-142-rua-command-fidelity/README.md).

| Split and release condition | Paired routes | Strict, native → mismatch | Changed state streams | First strict delay (ticks) | With complete follow-up, native → mismatch |
|---|---:|---:|---:|---|---:|
| Development, normal | 4 | 4 → 4 | 0 | 4 × 0 | 4 → 4 |
| Development, blocked | 4 | 4 → 4 | 4 | 3 × 21, 1 × 22 | 4 → 0 |
| Transfer, normal | 16 | 16 → 16 | 0 | 16 × 0 | 16 → 16 |
| Transfer, blocked | 16 | 16 → 16 | 16 | 10 × 21, 5 × 22, 1 × 23 | 16 → 0 |

- Every original and injected branch satisfied the last-ten predicate, release, tolerant and direct support checks. Neither arm had three consecutive ticks of unrelated finger contact. Both fingers touched the target at hand-back on every blocked route and on no normal route.
- First strict is the end of the first ten consecutive strict ticks. The **additional** 20-tick test passed whenever observable. For the mismatched blocked arm `strict20` is **unavailable**, not 0%. These timing summaries were specified after the two development pilots, before the other 38 trials. They are exploratory. There are four transfer layouts, not 32 independent scenes.
- All 40 new trials had identical action and state prefixes through tick 240 to their respective references. The new runs contained 120 confirmed delegation closures, 80 with time left, and 11,200 control ticks with a separate replay of every tick. All 800 altered scalars were confined to the direct gripper. A private reread checked both request tapes, the applied commands, and independent replays. No extra agent inference, information or time was granted. This is a simulator sensitivity test, **not** an observed adapter defect, a model ranking or a deployment speed measurement.

## Recount

```sh
D=experiments/shared/codex-238-rua-takeover-gripper-contract
python -B -I -S "$D/independent238.py"  # standard library, reads public evidence only
python -B "$D/card238.py"               # NumPy and Pillow
python -B -m unittest discover -s "$D"
python -B scripts/vla_diag_rua_audit.py --fairness
```

The public checks verify the published commitments and verdicts, not the private tapes or simulator. To reproduce from assets use the [Linux rebuild](../codex-139-rua-clean-rebuild/README.md) to obtain your own verified `$WORK/bank`. In the same headless CPU environment choose an unused output path, run group 0 once and verify its canonical digest against the published pilot. Then run groups 1–19 once each. Stop if any check fails; never reissue an uncertain ticket. The digest below excludes the trailing newline.

```sh
set -eu
D=experiments/shared/codex-238-rua-takeover-gripper-contract
R="$WORK/gripper-negative"
P=c13e2ad7204b752771ca4979291039537c6f3244318dcf051b47bbff671257f8
test ! -e "$R"
python -B "$D/run238.py" "$R" --bank "$WORK/bank" --group 0
cmp "$R/g0/group.json" "$D/pilot.json"
for g in $(seq 1 19); do
  python -B "$D/run238.py" "$R" --bank "$WORK/bank" --group "$g" --pilot "$P"
done
```
