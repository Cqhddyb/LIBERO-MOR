# RUA 三轨诊断卡 · Three measured executions per request

[实测报告](triad/report.html) · [逐题 CSV](triad/requests.csv) · [统计 JSON](triad/card.json) · [原始实验、证据边界与分母](../codex-374-rua-visual-triad/README.md)

```sh
python -B -I -S scripts/vla_diag_rua_triad_card.py --example --verify experiments/shared/codex-375-rua-visual-triad-card/triad
```

This audits all 96 completed runs against the [three independent pins](closed.json). Direct / Skill / Hybrid strict: 11 / 28 / 19 out of 32. No new inference or simulation is issued.

**想知道该改大脑、小脑还是交权逻辑吗？** 让两端每局都看同一份首帧、指令与公开传感输入，独立给出真实连续动作。保持它们的提案不变，只改变谁有权把动作写给模拟器。每条指令必须实跑 Direct（上层）、Skill（小脑全程）、Hybrid（上层可委托一个前缀）三局。把小脑猜对位置当作小脑完成任务、把交权当成改令、把改令当成任务获救，都会给出错误结论。

This is **one-look**, not per-tick visual replanning. The host observes end-effector height for hand-back. It measures a narrow control right, not code synthesis, continuous real-time Pace or autonomous recovery. All three modes pay for both endpoints. The task is to slide the named object to the reference object's depth, withdraw, and avoid disturbing the other two objects. Both directions share a reset. Do not pool these requests with other suites or count permutations as new skills.

**当时没交权，交了就一定好吗？** [固定提案和反馈规则，补齐 13 个未知分支](../codex-377-rua-delegation-counterfactual/README.md)：11 条失败转成功，2 条成功转失败。这项补测不加入原卡分母。

**哪些轨迹移动了另一个物体？** 见[反向角色复判](../codex-376-rua-reciprocal-verdicts/README.md)：用相同的 96 局区分两道都对齐、两次做成同一对象、两道都按指令完成。

## Offline demonstration, Python 3.10+, standard library

Run from the repository root. No downloads, simulator, checkpoints, GPU or private workspace needed. This round trip **invents** contacts, actions and times for format testing; never cite its scores.

```sh
python -B -I -S experiments/shared/codex-375-rua-visual-triad-card/test375.py
python -B -I -S -c "import runpy; s=runpy.run_path('experiments/shared/codex-375-rua-visual-triad-card/test375.py'); open('toy.json','xb').write(s['encode'](s['demo']()))"
python -B -I -S scripts/vla_diag_rua_triad_card.py --ledger toy.json --plan ae3a4835ce322db50d32be85b76b414484dd39ff1bace62a820e408e6b679dea --seal b849918a6d112b365def9f3d382a9f8ec57b64c362486ea6560e689058848c98 --out toy-report
```

`--out` requires a new directory. Use `--verify` instead to compare an existing complete report. Without either, the reader prints JSON. The toy contains all eight D/S/H success patterns; identical marginal scores can hide opposite rescues and losses.

## Register and export your own complete panel

1. **Freeze before running.** Publish your specification (both workers, checkpoint identities, exact prompt and preprocessing, skill data split, action convention, controller, request rule, resource and revision information). Commit its SHA-256 separately. `python -B -I -S scripts/vla_diag_rua_triad_card.py --register POLICY_SHA256` prints the registered host plan on stdout and its canonical digest on stderr. Save and independently publish the latter. This is not permission to reissue someone else's experiment.
2. **Use the trusted host, never a participant-side harness.** Import `vla_diag_rua_triad_card` from `scripts/`. Follow `plan['roster']` in order and each item's `order` and `keys` together. Exact [373 qualification](../codex-373-atlas-distractor-alignment/read373.py) is mandatory: 16 resets, 4 workspace–object graphs, two opposite requests each. Compare both resets, first RGB and measured start to the references. A different renderer or solver may need a separate profile. Never send a controller IDs, plans, geometry, masks, simulator state, grants, other proposals or judge results. Isolate the endpoints. See the [native example](../codex-374-rua-visual-triad/run374.py) for the measurement boundary, not as a general-purpose launcher.
3. **Capture and charge.** Reset separately per execution. One fresh 256×256 RGB8 front capture. Both endpoints receive the same `struct.pack('<i', x_um) + instruction.encode('ascii') + b'\n' + rgb_bytes` with public end-effector x in integer µm. Count reads at the renderer and ingress separately at both workers. Each returns a complete 280×7 row-major little-endian float32 OSC proposal in `[-1,1]`, and an optional initial quadrant (`0..3` = left far, left near, right far, right near relative to the camera; otherwise `None`). Keep the brain's boolean request even in modes that ignore it. Require exact repeated inputs, proposals, slots and decision across modes; do not reuse proposals instead of paying for independent inference.
4. **Record the real writer.** On tick `t` (zero-based), `z[t]` is measured **before** dispatch. Direct writes `B` throughout, Skill writes `S` throughout. If requested in Hybrid, `S` starts at tick 0. Switch to `B` on the first tick `223..254` where `z[t] - min(z[180:t+1]) >= 100000` µm, otherwise at 255. Continue at the same action index. This shared rule is checked, not inferred from a reported reason. Do not count a full Skill run as a handoff. `inspect_actions` checks every applied byte, including signed zero, against the authorized proposal. Store actual ingress and dispatch, not copies of intended values.
5. **Repeat physics independently, not the inference.** Use the measured command bytes, a new process and no rendering. Compare both `x` and pre-step `z`, post-step full-state digests and unrounded pose/contact commitments. The [signal schema and judge](../../../scripts/vla_diag_atlas_depth_alignment.py) use one 16-integer row per step. `motion` keys: `key` (registered execution), `start` (registered reset), `commands` (applied bytes SHA-256), `states` (`pin(chain)`), `raw` (unrounded evidence digest), `signals`, `sim_us=14000000`. `chain` contains 280 SHA-256 state digests. Independent measurement of `[x,z,motion]` is required. Never resubmit unknown or consumed keys; keep failures separately. This complete-panel reader refuses an incomplete denominator; it is not a score for partial runs.

```python
# Trusted host, after each completed run. Use the actual measured arguments.
r = card.project_trial(
    plan, index, role, mode, front=front_rgb8, reads=physical_reads, x=x_um,
    received=(brain_ingress, skill_ingress), proposals=(brain_bytes, skill_bytes),
    slots=(brain_quadrant, skill_quadrant), requested=brain_requested, owners=actual_writers,
    clock=clock_ns, applied=actual_step_bytes, z=pre_step_z_um, chain=post_state_digests,
    motion=primary, replayed=[replay_x_um, replay_z_um, independent_motion],
)
trials.append(r)
# Only after all 96: save canonical JSON and publish its digest independently.
ledger = dict(plan=plan, trials=trials)
print(card.pin(ledger))
```

`clock_ns` has the eight positive integer fields in `card.CLOCK`: `control = capture + brain_wait + skill_wait + dispatch < 120 s`. Include packet preparation and both sequential round trips. `brain_compute` and `skill_compute` are nested in their waits. `replay` is separate. Setup, reset and preheating are outside control. 280 simulated ticks at 20 Hz are 14 s; simulation pauses for decisions. `wall_minus_sim_ns` is signed and **not** the wait. `wait_ns` is the sum of the two measured round trips. Negative wall-minus-simulation time is possible.

Run `python -B -I -S scripts/vla_diag_rua_triad_card.py --ledger receipts.json --plan PLAN_SHA256 --seal LEDGER_SHA256 --out my-report`. JSON or `.json.gz` is accepted. `pin` uses compact ASCII JSON, sorted keys, no NaNs, no trailing newline. An independently timestamped plan and seal guard against later changes. They do **not** prove weight identity, actual execution, that only one frame was acquired, or replay independence. The compact ledger commits the proposals and differing tick indices, not raw actions or pixels. A reviewer needs the host's private originals to repeat byte comparisons.

## Reading the results

- `report.html` opens offline. `requests.csv` contains one row per instruction. Judge events are one-based; action divergence, slot, role, and hand-back indices are zero-based. `NC` is absent / not applicable, never a failed slot prediction. `card.json` contains exact counts by surface, target and reset plus clock totals, all three paired transitions, per-graph omission counts and reset intervals.
- Strict is the original final-window criterion. `low_impact` includes strict and permits at most two protected-contact ticks if all other safety gates hold. `lost` means strict was reached but did not survive to termination. Rejudging the reversed role does not create another trial. Two-way success requires **both** real instructions on a reset; single-target slices have no such denominator.
- In `pattern_dsh`, bits are strict outcomes in Direct / Skill / Hybrid order, independent of execution order. `010` can be separated into missed delegation and unsuccessful delegation. `001` is unique to the hybrid. D or S is an observed union, not a bound on a spliced policy. Changing ownership without changing a command earns no rescue credit.
- The paired interval is in **net successes per 32 requests**. It uses the empirical distribution of 16 whole-reset deltas, not 96 independent trials. Integer convolution enumerates the mass of resampling 16 resets with replacement; endpoints use nearest-rank 2.5% and 97.5%. `without_graph` gives `[net, remaining requests]`. These are descriptive, not population or architectural claims.
