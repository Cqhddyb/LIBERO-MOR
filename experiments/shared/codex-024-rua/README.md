# Stage 7 extension: local vision-language pose agent

The unit is one matched condition, not one tool call. This is a small, zero-shot
Qwen3-VL-2B-Instruct policy with a bounded pose tool. It is neither a native VLA
nor a reproduction of a third-party robot agent. It never receives a ground-truth
object pose, simulator handle, reward, task ID, success flag, or evaluation label.
A separate worker sees two live RGB images, proprioception, the instruction,
remaining ticks, and neutral feedback from the last request. No generated code is
executed. `qwen_tool.py` contains the full prompt and decoder configuration.

## Provenance and execution

- [Registration and amendments](../2026-12-23-codex-024-b2-b3-parallel-preflight.md).
- [Checkpoint pins](../vla-diag-multimodel-and-pace/expansion_pins.json): pin `qwen`, verify every runtime file (Git blob ID or LFS SHA-256). Only local loading is allowed.
- [Interface proof](bridge_check.json): independent π0.5 action and pose checks, `formal_n=0`. The π0.5 actions are **not** a source of agent motion.
- [Rejected dev runs](rejected_smokes.json) and [accepted dev pair](smoke.json): same non-Pace init 4, never counted. The final parser permits up to two decimals for centimetre arguments even though the prompt requests integers.
- The execution frame is parallel to world XYZ, translated by `(0,0,1)` metres for both target and observation. A `MOVE` anchors a pose at decision time, with an incremental world-Z rotation. `tool_pace.py` computes the 022 pose feedback at each executed tick. It is tested against `Bridge.request` at identical observations. A request cannot supply more than 20 control ticks. A rejection executes no tool action; separately charged brake ticks prevent infinite retries. `STOP` pads the rest of the horizon with holds and never implies success.
- Clock convention matches the existing Core Pace engine: measured, synchronized VLM work (preprocessing through decoding), no IPC or rendering in inference latency, two warmups excluded, `max(0, ceil(min(ms,2500)/50)-1)` wait ticks, raw latency retained. RTF is total inference wall time divided by simulated duration. Consecutive repetitions use within-episode adjacent responses only. Identical commands across a changing scene are not evidence of visual grounding.

Run the protocol tests and public metric audit from the checkout root with Python and NumPy:

```sh
D=experiments/shared/codex-024-rua
python -m unittest discover -s "$D" -p 'test_*.py'
python "$D/audit_rua.py"
```

The public audit checks the fixed 39 IDs, two tracks, CPU verdicts, matching handovers,
physical budget, timing and summary. It does not regenerate physical trajectories.
For a new physical run, use the frozen simulator environment, an idle RTX 4090,
the pinned local worker environment from `smoke.json`, and separate private output.
Do not launch the formal run on a different prompt or device than its accepted dev pair.

```sh
"$SIM_PY" "$D/run_rua.py" --python "$VLM_PY" --checkpoint "$QWEN" --gpu "$GPU" --out "$RUN" --smoke
# One invocation per shard, on separate idle devices. Pass in the newly generated proof.
"$SIM_PY" "$D/run_rua.py" --python "$VLM_PY" --checkpoint "$QWEN" --gpu "$GPU" --out "$RUN" \
  --shards 6 --shard "$SHARD" --smoke-proof "$RUN/dev/spatial_00_between_plate_ramekin__init4__s0/pair.json"
python "$D/audit_rua.py" --private "$RUN/formal" --out "$EXPORT"
```

The private audit additionally reconciles the exact executed action arrays, request digests,
reject/stop semantics, queue delays and gripper-preserving holds. Do not publish the raw run.

## Post-hoc check: command collapse

[Digest-bound counts](description.json) do not change the pre-registered result. Among 648 Lockstep and 471 Pace decisions, **all requested CLOSE, none requested OPEN**. In each track there were only two numerically distinct commands, selected on the first call in 33 and 6 episodes. No response exactly copied the prompt's example. All 39 pairs started with matching payload and response hashes/text across tracks. Within an episode the input digests changed; this includes the remaining budget and feedback and does **not** prove visual use. These are observations about a fixed tool policy, not an explanation of its internal mechanism. Render and inference GPU co-location was not independently verified in this run; do not interpret latency as an isolated hardware limit.

Recompute from the private decision logs after verifying the public ledger:

```sh
python "$D/describe_calls.py" --private "$RUN/formal"
```
