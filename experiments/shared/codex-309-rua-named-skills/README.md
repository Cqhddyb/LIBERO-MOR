# Named skills at two control returns

[Registration](../2026-12-30-codex-309-rua-named-skills.md) · [Bridge](../../../scripts/vla_diag_rua_named_skills.py) · [Serial adapter](adapter309.py) · [Recorded peer](worker309.py) · [Independent reader](recount309.py)

**The robot can return control on schedule while the supervisor makes the wrong decision.** Record both. This is an upper-controller benchmark with a forced first dispatch, not an end-to-end manipulation score. A 280-tick `wait` still occupies its entire control block. The fixed skills use privileged geometry; the supervisor does not. Never give the supervisor a placement label or a list of known successful continuations.

| Control return | Supervisor receives | Allowed command | What the evaluator checks |
|---|---|---|---|
| 280 | User request and current front/wrist RGB | `wait` or `retry` | Leave the first object alone, or try moving it to the other container relative to the first dispatch |
| 560 | Same request and **new** front/wrist RGB from the selected continuation | `tray` or `basket` | Send the second object to the selected destination |
| 840 | No further question | None | Confirm the last grant, judge both placements and check physical replay |

`INVALID` ends the session **before** the next block. It is a measured refusal, not a transport timeout. Use the same fixed 20 Hz lockstep schedule for all participants. Do not compare timings against a host with a different camera or concurrency profile. A renderer may be kept within one reset, but each hand-back needs two independent productions of the ordered image pair. The policy receives one of the two matching pairs, not four views.

## Try an external supervisor

Python 3.10+, from the repository root. The demo uses an actual child process on synthetic images, with no model or simulator.

```sh
D=experiments/shared/codex-309-rua-named-skills
python -B -I -S "$D/adapter309.py" demo
python -B -I -S "$D/read309.py" dev verify
python -B -I -S "$D/recount309.py" dev
# NumPy is needed by the multiprocessing integration tests only:
python -B -I -m unittest discover -s "$D"
```

Implement a trusted JSONL executable. Each line contains only `text` and `rgb` (base64 of two consecutive 256×256 RGB8 images). Use [respond](adapter309.py) to check the packet and bind the reply to the exact question. The model must choose a skill **from that question**. An unknown skill or an answer to a different question aborts the run, with no fallback or resend.

```python
# Add the absolute directory containing adapter309.py to sys.path in your executable.
import sys
from adapter309 import respond
from my_agent import choose  # choose(text, front_rgb_bytes, wrist_rgb_bytes) -> str
while line := sys.stdin.buffer.readline(530001):
    sys.stdout.buffer.write(respond(line, choose))
    sys.stdout.buffer.flush()
```

For your own runs, use the **serial** [fresh-camera host](../codex-305-rua-live-camera/README.md) throughout. Perform its physics self-test first. Set `ADAPTER`, `PEER` and `LOG` to absolute paths. Make this trusted wrapper executable and use its absolute path as `--worker` for `freeze` and `run`:

```sh
#!/bin/sh
set -eu
umask 077
exec python -B -I -S "$ADAPTER" serve --peer "$PEER" --log "$LOG"
```

Use a **new** log path on each separately authorized panel. Pin the wrapper, adapter, underlying peer, weights and decoding in the participant identity. The wrapper alone cannot attest to the model. Reserve against all prior attempts before starting. Leave the inner 100 s timeout below the host's 120 s limit. Check the complete sealed ledger with the original plan digest:

```sh
python -B -I -S "$D/adapter309.py" audit --ledger "$OUT/ledger.json" --plan "$PLAN" --log "$LOG"
```

The reader verifies the original host ledger, serial ordering, question hashes reconstructed from recorded view digests, translated commands, replies and return ticks. The named packet's byte digest is logged rather than regenerated from unpublished pixels. This is a trusted local protocol, not a sandbox for untrusted executables. The recorded parallel experiment below uses a separate per-instance join and worker-log audit, not the serial reader.

**中文接入**：先跑 `demo`，再实现只收当拍前腕双图与用户请求、返回一个技能名的 `choose`。将上方包装器交给 305 串行入口，分别冻结开发和迁移，不重发失败或状态未明的试次。`audit` 同时给出委托次数、是否准时交还、拒判后未发段数、真实时钟、双物末态、搬运见证和低影响结果。并发收件不可按到达顺序直接塞进串行打分器。

## Development: incomplete by design after a host failure

[Interruption](dev-interruption.json) · [Remaining positions](dev.json.gz) · [Card](dev-card.json) · [Communication gate](gate.json)

The first four positions were submitted before a pipe routing error. One initial grant returned at 280; no real question reached the worker in that batch. All four were quarantined. The repaired host ran only positions 4–15 with the original session identities. **Coverage is 12/16; there is no full development score.** No new start was substituted. The 12 positions are just three resets crossed with two instructions and two first dispatches.

- **Control:** 36/36 issued blocks returned at the prescribed tick; 10,080 ticks and 12 complete paths were replayed. There were 24 decisions, 48 freshly acquired image pairs and zero pixel cache hits. The interrupted position is separate from these counts.
- **Decision:** the supervisor chose `retry` in all 12 cases: five already correct, five wrong and two unresolved. The second destination was correct on 10/12. It rescued 2/2 opportunities with a transport witness, but lost four completions that would have had a witness by waiting with the **same second destination**. All four also lost strict success. For none of the six instructions did both first dispatches lead to a witnessed completion (0/6).
- **Outcome:** strict 4/12, witnessed 2/12, low-impact 4/12. With the four missing positions unresolved, the possible counts over all 16 are 4–8, 2–6 and 4–8 respectively. These are missing-data bounds, not statistical intervals.

For this Qwen3-VL-8B-Instruct worker the common assistant prefix `Skill:` is followed by one complete space-prefixed token. The bare word `tray` would require two tokens; the preflight rejected that variant before inference. The policy compares the two admitted logits once and stops on ties. This differs from the [boolean interface](../codex-300-rua-live-split/README.md) in wording and token representation. Do not use it to infer an isolated architectural effect, training coverage or a throughput gain.
