# A fixed motor stream from an actual physical episode

[Study](../2027-01-01-codex-456-rua-physical-motor.md) · [Source cases](../codex-446-atlas-native-lift/README.md) · [Sensor transport](../../../scripts/vla_diag_rua_recorded_motor.py) · [Recorded receipts](recorded.json) · [Synthetic commissioning](../codex-455-rua-fixed-motor-parity/README.md)

From the repository root with Python 3.10+ and NumPy:

```sh
D=experiments/shared/codex-456-rua-physical-motor
python -B -I "$D/physical456.py"
python -B -I "$D/test456.py"
```

The public reader checks 5 sealed physical records, their independent replay commitments, the proposed/applied hashes and the 3 routing schedules. The tests use artificial sensors. Only an organizer with **the original** private store can add `--store ABSOLUTE_PATH` to `physical456.py` to recheck the original data and run the lookup pipes. This is not a policy or simulator launcher.

| Source | Episodes / native chunks | Proposed → delivered rows | Gripper outside {−1,0,+1} | Returns → direct in alternating path | Matches |
|---|---:|---:|---:|---:|---:|
| MolmoAct2, H=10 | 1 / 28 | 280 → 280 | 272 | 14 → 14 | 3/3 |
| TBD-VLA, H=12 | 4 / 96 | 1,152 → 1,120 | 1,120 | 48 → 48 | 12/12 |

One shared start, five accepted native episodes. **Not 15 independent trials.** The remaining three original cells have no results here. We checked 32 unexecuted proposals and did not pad or step them. The actual alternating and other two output tapes equal the original tape attested by the independent physical replay. There is no new counterfactual physics, autonomous routing or evidence of task performance improvement here.

## Use a recorded episode without repeating inference

The trusted host saves the original native dual-view packets and replies in the format of `vla_diag_lift_native.control`. First validate the source identity, instruction, first-screen references, private tape and physical evidence separately. Pass only a trusted folder of `qTTT.spent`/`qTTT.reply` pairs, original instruction, admitted screen, original H (1–20), full stats and the actual 280×7 little-endian float32 command bytes to `vla_diag_rua_recorded_motor.replay`. It returns `(report, alternating_bytes)`; keep the second item private. No submitted policy code runs. The lookup requires unique model-facing observations within each stream: it cannot model hidden history or disambiguate identical inputs. It only exposes the original observation at a decision point. The sensor-read counts describe reads of that recording; they are **not** GL draws or evidence of reduced latency.

[OFT physical design](plan.json) reserves the definition of a separate 4-request cohort on the same start. It neither authorizes nor proves any attempts. It does not complete a missing cell of either earlier policy.

**OFT status:** the reserved service stopped on a device-ownership check after loading and before the first reset. No policy input, simulation or replay was issued for these four requests. The service is spent. There is no OFT physical result here. Do not run the orchestration code to fill this gap.
