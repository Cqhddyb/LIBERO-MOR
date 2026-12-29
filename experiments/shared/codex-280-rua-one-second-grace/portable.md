# RUA hand-back timing / 技能交还时间检查

离线工具，不控制机器人，不接触权重。使用 Python 3.10+ 标准库。解压后先跑 `python -B -I -S verify.py`，从原物理回执重算两次实验的卡。核对的是公开记录和事件，不是重跑私有模拟。下面的示例与正式数据分开。

Run from the extracted directory (PowerShell or a shell). Use a new output folder for the synthetic example. The test creates fake logs, not a policy result.

```sh
python -B -I -S verify.py
python -B -I -S experiments/shared/codex-280-rua-one-second-grace/test_panel280.py
python -B -I -S experiments/shared/codex-280-rua-one-second-grace/fixture280.py demo
python -B -I -S scripts/vla_diag_rua_timing_panel.py demo/plan.json
```

The last two commands should print the same SHA-256. Substitute that value for `PIN` here:

```sh
python -B -I -S scripts/vla_diag_rua_timing_panel.py demo/plan.json --records demo/records.json --pin PIN
```

Compare the result to `demo/expected.json`. The fixture has three arms tied at 2/4 that do not solve the same requests. `verify.py` instead reads the released, fully paired 63-start sensitivity panel for each of two recorded policies. Both use 280 steps at 20 Hz. **Do not add their denominators** or compare against a run with extra time.

## 接入自己的记录 / Independent logs

1. **Freeze one source.** One ordered roster per skill and unchanged evaluator. Use `demo/plan.json` as a format example. `reset` binds the scenario and starting state, `goal` binds its requested predicate, and `commands` is SHA-256 over the unmodified applied commands. A request is unique within a roster. Retain the plan digest from the first command **before collecting intervention results**.
2. **Measure fixed commands.** Float32 little-endian row-major 280 × 7, finite normalized values in `[-1,1]`. Channels 1–6 are arm increments and the last is the gripper. Keep the command, camera, reset, input permissions and clock profile fixed across arms. Apply the original stream; do not query a policy again when observations change. Use a fresh state for each changed branch. Never send private state or a judge callback to an agent.
3. **Count acknowledged ticks.** First three consecutive positive gripper commands, then three consecutive negative ones; zero interrupts the current run. `immediate` returns at that second confirmation. `delayed` lets the skill run for exactly 20 more ticks without resetting on subsequent actions. At return, revoke the grant, test rejection of a stale write without stepping, then apply six positive zeros and the exact last gripper command until the original horizon. No trigger or no remaining ticks means `{"reuse": <original replay digest>}`; do not rerun that arm. For changed arms `host` must be the *observed* grant record, with the confirmed opening, writer counts, refusal and return event as shown in the example. `continue` has no tested hand-back and uses `null`.
4. **Collect rather than fabricate.** Each row of `records.json` has `continue`, `immediate` and `delayed`. Use `request` = digest of the matching plan row, `applied` = raw applied bytes in lowercase hex, `states` = 280 post-step state SHA-256 values, and `process` = trusted single-target Atlas event readout. `replay` is the digest of `{request,applied,states,process}` from a **separate replay**. JSON digests use Python `json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()` and SHA-256. Post-step state hashes must agree up to and including the last delegated action. Do not resubmit uncertain commands. No partial score if any row is missing.
5. **Interpret outcomes.** Read `all` first. Three-bit order: unmodified / immediate / delayed. `101` means the original success was lost on immediate return and restored with 20 more skill commands. `110` is the opposite cost among previous successes. `changed` excludes unchanged paths. `held20` uses only trajectories with a full 20-step follow-up and is null when there are none. `arrival` splits first goal confirmation at/before the delayed hand-back from first confirmation later. Neither validates that an agent understood the task.

The checker can reject inconsistent receipts; it **cannot** authenticate independent collection, prove sensor fairness or reconstruct an unpublished physics state. The examples deliberately synthesize all fields. Never copy the fixture generator into a real logging pipeline.
