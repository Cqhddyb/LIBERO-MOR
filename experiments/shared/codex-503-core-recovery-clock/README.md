# A recovery clock for real perturbations, not just assigned tests

[Study log](../2027-01-02-codex-503-core-recovery-clock.md) · [Reader](../../../scripts/vla_diag_recovery_clock.py) · [Full counts](report.json) · [Supplement](physical.json)

**同一个策略也可能很会救掉落，却应付不了目标突然挪走。** OpenVLA-OFT 在 35 次确认掉落中，强制开夹结束后第 60 步截止时已有 32 次稳定重抓；另一条执行中 39 次目标实际被挪动，只有 2 次位移测试严格完成。TBD-VLA 有 37 次掉落后再提起，其中 23 次严格完成，9 次曾经严格达标又失守；不能将这 9 次归为“没抓回来”。这些都是各自的实测，不是十策略逐位相同初态下的比较。

## Use a completed Core directory

After [running a full self-check](../../../docs/vla_diag_quickstart.md), from the repository root, with Python 3.10+ and NumPy:

```sh
python -B -I scripts/vla_diag_recovery_clock.py --out "$RUN_A" --text
python -B -I scripts/vla_diag_recovery_clock.py --out "$RUN_A" "$RUN_B"
```

Omit `--text` for JSON. Each output key is the corresponding card digest. Supply one complete run per participant, not the smoke bundle or the same ledger twice. The reader reruns the existing ledger, replay receipt and card checks and verifies coverage, group identities, target lists, shift vectors and recovery times. An incomplete ledger or a within-policy handover mismatch is an error. Cross-policy differences restrict **only** the shared panels. Neither hashes nor matching logs authenticate a model or prove that every event is true. No new replay, policy, server or simulator is called.

## What counts

- **Assigned:** 8 source tasks × 5 starts from the existing Core, not the entire 100-start clean panel. Three object, three goal and two long-horizon tasks. One clean, one approach displacement and one grasp slip run per start. These are **three executions**, not simultaneous interventions. Compare terminal strict outcomes against clean using `strict_clean_vs_shift` and `strict_clean_vs_slip`. The four cells include gains as well as losses. Strict still means the final ten ticks with the goal true and no monitored finger contact.
- **Delivered:** moving the first target requires a trigger and an applied vector. `stable_any` is a subsequent stable grasp of **any** primary target. It need not be the displaced object or a new grasp. For slip, two consecutive stable grasps at least 35 mm above the initial height trigger 15 commanded open ticks. The drop flag requires at least three ticks without finger contact and at least 15 mm of descent from the trigger height. The monitor records a stable regrasp of that same object and separately a relift to at least 35 mm. Terminal strict does not require either flag. The number of forced ticks alone does not prove a drop.
- **Deadline:** `H = trigger + 15`, not the instant of confirmed detachment. For each confirmed drop count regrasp at or before `H+w`, observed miss, or insufficient follow-up without a hit. `w` is 20, **60** or 120 simulation steps. A regrasp inside the opening counts by the deadline and is also disclosed separately. A late trigger cannot erase an already observed regrasp. `hit_full / full` uses only runs observed through the deadline. This clock is neither inference latency nor wall time. `hit_and_strict` needs a regrasp by the deadline **and** success at the original horizon, not task completion by the deadline.
- **Shared:** require equal handover digests across *all submitted runs*, confirmed drops and complete follow-up for everyone. `all_clean` additionally requires every participant to pass clean at that start. Results are null when no start qualifies. The 60-tick panel also reports every task and each omission. The support depends on the participants. Neither trigger time, physical fall, nor residual time to finish the task is standardized by this criterion.
- **Loss after success:** `lost` means a ten-tick strict streak occurred but terminal strict failed. `strict20` is a successful **additional** 20-tick follow-up; its denominator is `followed`. `relaxed_only` allows receiver contact in the terminal window. `other_run3` records three consecutive ticks with contact outside target and receiver sets. Flags can overlap. Neither one measures damage.

## Ten archived native policies, each on its own matched starts

C, D and S are assigned clean, displacement and slip strict counts, each out of 40. Move and Drop count actual shifts and confirmed drops. D20, D60, D120 are **regrasp by deadline / observed miss / unresolved** out of Drop. Lift counts relifts after confirmed drops. Finish and Lost are subsets of Lift. Joint requires both exposures and strict on all three executions. Tasks counts source tasks with ≥1 Joint, out of 8.

| Policy ID | C | D | S | Move | Drop | D20 | D60 | D120 | Lift | Finish | Lost | Joint | Tasks |
|---|---:|---:|---:|---:|---:|:---:|:---:|:---:|---:|---:|---:|---:|---:|
| cogact | 38 | 7 | 29 | 40 | 40 | 10/30/0 | 28/12/0 | 33/7/0 | 31 | 28 | 0 | 6 | 3 |
| groot_n1 | 29 | 5 | 17 | 40 | 40 | 7/33/0 | 28/12/0 | 31/9/0 | 29 | 17 | 3 | 3 | 2 |
| intact_zero | 34 | 2 | 1 | 40 | 38 | 0/38/0 | 0/38/0 | 0/38/0 | 1 | 1 | 0 | 0 | 0 |
| molmoact2_libero | 38 | 26 | 31 | 40 | 40 | 7/33/0 | 36/4/0 | 37/3/0 | 37 | 31 | 1 | 20 | 6 |
| openvla_oft | 18 | 2 | 25 | 39 | 35 | 6/29/0 | 32/3/0 | 32/3/0 | 31 | 24 | 3 | 1 | 1 |
| pi05 | 36 | 19 | 34 | 40 | 40 | 17/23/0 | 38/2/0 | 39/1/0 | 39 | 34 | 2 | 14 | 6 |
| pi0_fast | 35 | 20 | 33 | 40 | 40 | 10/30/0 | 33/7/0 | 36/4/0 | 36 | 32 | 1 | 18 | 7 |
| smolvla | 24 | 0 | 14 | 40 | 32 | 5/27/0 | 18/14/0 | 22/10/0 | 22 | 14 | 0 | 0 | 0 |
| tbdvla | 36 | 15 | 23 | 40 | 40 | 5/35/0 | 31/9/0 | 33/7/0 | 37 | 23 | 9 | 11 | 6 |
| univla | 26 | 1 | 16 | 40 | 39 | 6/33/0 | 28/10/1 | 29/9/1 | 28 | 16 | 5 | 0 | 0 |

**Important fairness limit:** 400/400 within-policy triples share a physical handover digest. **0/40** starts have an identical digest for **all ten** participants. All three ten-way comparisons are therefore unavailable, not 0% recovery. This does not imply that every pair differs. These are descriptive within-policy measurements, not evidence for a training or architecture explanation. The 400 slots reuse tasks and are not independent samples.

## Recompute from public files

```sh
D=experiments/shared/codex-503-core-recovery-clock
python -B -I "$D/recount503.py"
python -B -I -S "$D/audit503.py"
python -B -I -m unittest discover -s "$D"
```

The [organizer extraction](evidence503.py) verifies all 10 gates and 67 original shards before interpreting rows. It uses the original [024](../codex-024-b3/README.md) and [030](../codex-030-benchmark-execution/README.md) commitments. The supplement publishes no raw states or actions. [Recount](recount503.py) combines it with the frozen ledger, event arrays and pairing map. [Independent verification](audit503.py) counts sets from the public arrays without loading the scorer. This checks arithmetic, not the private extraction. Canonical report SHA-256: `27d8dfaadd10f4e9ea61fcbb08209160c19eea275efb923ee41216df1d7cb52c`.
