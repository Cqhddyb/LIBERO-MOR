# Does a policy keep the same successes under displacement and time pressure?

[Registration](../2026-12-31-codex-342-pace-displacement.md) · [All cards](cards.json) · [Recount](recount342.py) · [Score your own 39-condition panel](../../../scripts/vla_diag_joint_stress.py)

**中文**：把同一任务、同一初态的四个严格终点按「锁步干净、锁步位移、受限干净、受限位移」排列。`1110` 表示前三项都过，只有叠加时失败。不能把所有叠加失败都归为这种情况，也不能把缺少前三项全过的样本写成零失守率。位移按条件分配统计，不假定每条轨迹都实际触发。下表是已有轨迹的复算，不是新增试次。

**π0.5 lost only one success in the full 39-condition total, but not just one start.** On the 15 starts eligible for all four cells, the displaced condition went from 8 to 6. Five previously successful starts failed; three previously unsuccessful starts passed. All five losses occurred where clean execution passed under both clocks. In a different Core comparison, π0.5 was 21/35 both with and without transient occlusion, yet lost seven successes and gained seven. A net change is not the number of disrupted cases.

## Original denominators and task breadth

All scores are strict terminal outcomes. Each of 20 Core tasks has **five distinct clean initial conditions**, not retries. The Pace panel has 39 conditions: 24 clean and 15 assigned the displacement probe. Only 15 matched clean controls exist for the latter. The nine clean-only conditions stay in the first table. Do not compare success fractions between columns as a treatment effect.

| Native policy | Clean /100 | Tasks ≥1/5 /20 | Tasks 5/5 /20 | Lockstep → Pace /39 |
|---|---:|---:|---:|---:|
| OpenVLA-OFT | 33 | 13 | 3 | 9 → 16 |
| π0.5 | 76 | 20 | 7 | 29 → 28 |
| UniVLA | 54 | 15 | 7 | 14 → 1 |
| GR00T-N1.7-LIBERO | 63 | 17 | 6 | 17 → 14 |
| CogACT-Libero | 81 | 19 | 12 | 23 → 21 |
| pi0-fast | 79 | 19 | 13 | 29 → 10 |
| SmolVLA | 53 | 16 | 5 | 10 → 14 |
| INTACT-zero | 68 | 18 | 7 | 20 → 20 |
| TBD-VLA | 71 | 20 | 7 | 26 → 20 |
| MolmoAct2-LIBERO | 85 | 20 | 13 | 32 → 6 |

For example, UniVLA and SmolVLA are one success apart. SmolVLA spans one more task, but UniVLA passes all five starts on two more tasks. Neither property identifies training exposure, recovery within an episode or transfer to new tasks. `core.probes` gives both directions of change for each of the 11 probes. Compare each probe only to its matched clean controls. A rebound instruction can change the requested object; do not interpret all probes as invariance tests. The 345 non-consuming cells have no transition table, not 345 failures.

## Joint conditions at the same 15 starts

A row counts successes on exactly the same starts in four conditions. `L` = Lockstep, `P` = measured 20 Hz Pace, `0` = clean, `1` = C3a displacement assigned. `1110 / first three` counts the joint loss among starts passing L0, L1 **and** P0. `1111` is success in all four. The last column keeps P1 successes with at least one earlier failure visible; the four cells are separate runs, not four temporal stages.

| Native policy | L0 | L1 | P0 | P1 | 1110 / first three | 1111 | Other P1 passes |
|---|---:|---:|---:|---:|---:|---:|---:|
| OpenVLA-OFT | 6 | 1 | 9 | 2 | — | 0 | 2 |
| π0.5 | 14 | 8 | 15 | 6 | 5/8 | 3 | 3 |
| UniVLA | 9 | 0 | 1 | 0 | — | 0 | 0 |
| GR00T-N1.7-LIBERO | 9 | 1 | 10 | 1 | 0/1 | 1 | 0 |
| CogACT-Libero | 14 | 2 | 11 | 2 | 0/2 | 2 | 0 |
| pi0-fast | 12 | 9 | 6 | 1 | 2/3 | 1 | 0 |
| SmolVLA | 8 | 0 | 9 | 0 | — | 0 | 0 |
| INTACT-zero | 13 | 1 | 13 | 1 | 0/1 | 1 | 0 |
| TBD-VLA | 14 | 6 | 13 | 2 | 4/5 | 1 | 1 |
| MolmoAct2-LIBERO | 15 | 9 | 6 | 0 | 3/3 | 0 | 0 |

**Do not rank by the conditional fraction.** There are three starts on each of five tasks, not 15 independent tasks. The subset spans two Object, two Goal and one LIBERO-10 task, no Spatial task. π0.5's five joint losses appear on three tasks; omitting one task at a time gives 3/6 to 4/5. All three MolmoAct2 joint losses are initializations of the same bowl-on-plate task. Omitting that task leaves **no** qualifying starts. A dash means a zero denominator. `joint_loss_all` always uses all 15. The fixed 100 ms and 250 ms conditions in the JSON reuse the original lockstep labels; never add these contrasts as extra independent samples.

**Separate tool-agent check.** The [Qwen3-VL-2B pose worker](../codex-024-rua/README.md) is 0/39 under both clocks. All 15 matched patterns are `0000`; its conditional loss is undefined. This is a floor, not timing robustness. It supplies neither synthetic tracks nor Core breadth. It is not an eleventh native model. Do not pool it with the [two-worker hand-back test](../codex-341-rua-physical-pipes/README.md).

### Boundaries

- C3a is a **conditional** 8 cm displacement on approach within 12 cm in the [original evaluator](../vla-diag-four-suite-core-probes/auditable_verifier.py). These are assigned conditions, not a known count of delivered pushes. Different controllers, seeds or action histories may change whether and when a trigger fires. We did not filter on trigger, endpoint or improvement. `1110` describes observed outcomes, not proof of interaction causality or a model architecture limitation.
- Pace charges inference against a finite physical budget. The compact labels cannot reproduce action histories or measure extra real-world time. Read the [original latency and starvation table](../codex-024-b3/ten_policy/table2_stage7_pace_closed_loop.md) separately. Source ID correspondence does not prove identical underlying trajectories. The two added native policies have the additional verified Pace replay coverage described [here](../codex-024-b3/README.md); do not extend that claim to the other eight. The pose worker has matched recorded handover hashes for all four cells.
- This is a post-hoc analysis of the same 5,255 applicable Core results and 1,560 native timing results, plus 78 separately audited tool outcomes. No change to the frozen denominators. The [081 pairing](../codex-081-full-process-core-paired-matrix/README.md) supplies keys only, not labels or new evidence.

## Recompute and use

From the repository root with Python 3.10+ and NumPy. No GPU, model, or simulator. The archived reader calls the original audits and checks the canonical ten-policy release against the original ledger. Expected card digest `31bf4a6f7149b85f2d6118a1a21ef0b4093e054e20108ab619d4aacf96dbc7e4`.

```sh
D=experiments/shared/codex-342-pace-displacement
python -B -I "$D/recount342.py"
python -B -I -m unittest discover -s "$D"
```

For **a new policy** the keyed reader needs only the Python standard library and the frozen manifest. It scores the timing panel, not Core. Register one supervisor or policy configuration and all tracks **before** evaluation. `CONFIG_SHA` is a lowercase 64-character digest of that frozen configuration. Use `pose_tool` only for the two-track pose protocol, not as a shortcut for incomplete native runs.

```sh
python -B -I -S scripts/vla_diag_joint_stress.py --register native --participant "$CONFIG_SHA"
python -B -I -S scripts/vla_diag_joint_stress.py --panel results.json --plan "$PLAN" --seal "$SEAL"
```

Retain `plan` from the first command. The input is an object with exactly `registration` (the corresponding returned object) and `rows` (one object per episode ID and track, in any order). Each row has exactly `episode_id`, `track` and a Boolean `strict` from the trusted evaluator. Use all 156 or 78 records respectively. Compute the independent organizer seal over the complete reviewed object with `hashlib.sha256(json.dumps(doc,sort_keys=True,separators=(',',':'),allow_nan=False).encode('ascii')).hexdigest()`. A seal protects against drift, not dishonest data. The organizer must verify the worker identity, clock, episode, replay and endpoint evidence first. Never pass these evaluator keys to the policy. The reader cannot infer missing rows or validate self-reported outcomes.
