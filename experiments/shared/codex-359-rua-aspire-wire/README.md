# Official ASPIRE Worker on the VLA-Diag socket: what actually arrives?

[Prior registration](../2026-12-31-codex-359-rua-aspire-wire.md) · [Wire runner](wire359.py) · [Authorized views and sink](session359.py) · [Public receipt](receipt.json) · [Recount](verify359.py)

**这是官方 Worker 的真实进程间传输测试，不是模型推理或物理成功率。** 从已封存的公开 FastWAM 轨迹中只取 111 个非保持命令。每个命令按左右顺序拆成两组，每组 6 个关节及 1 个夹爪；经过官方 `robot.move_joints` 和 `api.action` 后，在本项目接收端逐条核对。普通主臂单独直控不被该接口接受，不能靠虚设第二台机器人绕过，也不能计为模型失败。实际 LIBERO 单臂接入须另验适用的动作原语。

## Findings

| New process and private workspace | Read RPCs | Scripted coding replies | Action RPCs / feedback | Charged / available | Final observation |
|---|---:|---:|---:|---:|---|
| Playground | 19 | 4 incl. coordinator | 3 / 3 | 3 / 5 | `[0]`, reset, `[0,1]`; no refund; `done`, curate, `finish` |
| Frozen Exam / archive | 230 | 4 | 111 / 111 | 111 / 111 | Three **incremental** groups of 37; no prefix duplication |
| Frozen Exam / revise | 9 | 3 | 1 / 1 | 1 / 3 | Append executed; revision rejected before execution; `give_up` |
| Frozen Exam / ordinary main robot only | 6 | 2 | 0 / 0 | 0 / 3 | Tool returned `invalid_request`; `give_up` |
| Frozen Exam / request two steps with one left | 7 | 2 | 0 / 0 | 0 / 1 | Tool returned `truncated` before sending; `give_up` |

- 435 framed RPCs across five processes. **111/111** original vectors match archival JSON, including order, both true seven-channel masks, 1,554 scalar values and the 222 gripper values (a subset). No clipping or rescaling. One logical sink step per command, **not** the original simulator substeps. No reproduced motion, no terminal holds, no physics, no elapsed-time claim.
- The Worker got synthetic RGB. All 14 images re-encoded by the Worker matched decoded source pixels. 11 distinct `(session, generation, frame)` captures, three same-frame cache hits. This tests identity and reuse, not camera speed or perception. The state view is the last command plus zero velocities, not measured joints.
- The coordinator wrote one fixture note, not a learned skill. The official library sealed five files. Each new Exam had the same checked library before and after execution; its note was visible in the worker's coding requests. **Causal skill use is unknown.** The note includes an upstream date, so file and library digests can change across days or OSes. Two local runs produced byte-identical projections. They are not independent samples.
- Each `done` or `give_up` is a **fixed** API declaration. The 044 boolean guard is set fail-closed; the public independent verdict and scores are `null`, not a failed episode. Six handles and 15 scripted replies, zero external model or vision requests. This is not a leaderboard entry or an ASPIRE result.

## Recount without the external checkout

Use Python 3.12 with Pillow 13.0.0 and NumPy 2.6.0. The reader recovers the [052 commands via 106](../codex-106-robotwin-fastwam-replay/archive106.py), compares the expected actions and grippers against sink digests, checks the full RPC order, credits, feedback, frozen library and terminal sequence, and replays the [044](../codex-044-rua-roborsibench-live-host/roborsi_live_host.py) host accounting. Program hashes bind the observed wrapper; digests are integrity checks, not external attestation. No model, paid gateway, upstream checkout or GPU needed.

```sh
D=experiments/shared/codex-359-rua-aspire-wire
python -B "$D/verify359.py"
python -B -m unittest discover -s "$D" -v
```

## Reproduce the IPC qualification

Use a clean LF checkout of [RoboRSIBench](https://github.com/Scalelab-Evolve/RoboRSIBench) at `1feec5938202779c61056ae4b218a8b5d1ae3679` with `policy/aspire/upstream` initialized at its Gitlink `fa00f0ef2bc1d91d594b9aa502c22133c9f538f7`. Keep environments outside both trees. The [integration guide](https://scalelab-evolve.github.io/docs/zh/docs/roborsibench/policy-library/aspire/) separately documents real model billing and manual perception-service startup; neither is part of this qualification. Local run: CPython 3.12.16, numpy 2.6.0, scipy 1.18.1, Pillow 13.0.0, PyYAML 6.0.5, requests 2.34.2, jsonschema 4.26.0.

```sh
python -B "$D/wire359.py" --checkout /path/to/RoboRSIBench --output new-receipt.json
python -B "$D/verify359.py" new-receipt.json
```

The only executable program inputs are fixed templates and finite numbers from the pinned archive. The child uses pristine imported modules, API calls over a connected socket and an isolated working directory. Unix uses `run_policy`; on Windows (tested) only the stream constructor changes, then the original `PolicyClient`, `handshake`, `interact`, Worker, registry and Executor handle the session. No general sandbox for untrusted code is claimed. No original source, prompt, RGB, request ID or machine path is redistributed. `raw049` commits to the local receipt, `public049` omits its path and digest.

### What changed relative to the earlier contracts

1. The literal [031](../codex-031-atlas/aspire_surface.py) / 033 fixture requires `upstream/REVISION`. The real submodule uses a Gitlink, so this test uses [049](../codex-049-rua-aspire-policy-preflight/aspire_policy_preflight.py), clean commits and imported file digests. No synthetic `REVISION` was inserted. Each 044 event is checked by 033, but this is **not** a 033 manifest or trace. In particular the actual Playground emits post-settlement reads, curation and `finish`; we retain them rather than force the declaration to be last.
2. The atomic read allowlist exposes only the fixture's instruction, budget, frame, logical time, public description, two endpoints' qpos/qvel and front RGB. Robot keys project `robot/state`; RGB projects `view/front/rgb`. Only fixed tool names, fixture prompt metadata, seed and generation come from the session layer. No generic prefix permission. Every action needs feedback with its own observation reference before the next request.
3. Ordinary main-only joint control and two populated synchronized groups are different capabilities. A physical comparison must additionally match units, frames, joint limits, action timing, controller semantics, sensing, inference gateway and an independent checker/replay. Do not infer LIBERO single-arm compatibility, Direct/Hybrid gains or skill transfer here.
