# Learned one-look Direct / Hybrid · 相同提案，只改变交权权限

[登记与耗用顺序](../2026-12-31-codex-369-rua-alignment-authority.md) · [摆位题与物理判据](../codex-367-atlas-depth-alignment/README.md) · [固定提案传输校准](../codex-368-rua-contact-parity/README.md) · [接入自己的宿主](../codex-370-rua-paired-diagnostic-card/README.md)

一个复位，两种相反的移动指令。任务要求把指定物体沿桌面推至和另一个物体同一进深，释放并保持旁物不动。只用“最后是否对齐”会把推错物体也算成成功。每条指令各实跑一次 Direct 和一次 Hybrid，独立复位和重新推理。大脑与小脑各自基于同一个首帧和原指令提交完整的 280×7 连续动作，双方的等待均计入预算；只有 Hybrid 可以把控制权交给小脑。

## Result

**8 actions changed; all eight corrected the selected slot. No task was rescued.** Of ten grants, all ten returned by the public height rule and two requested the same motor output as Direct. The specialist alone selected the right slot in 43/46 queries. An unchosen proposal is not an executed task. No score is claimed for an always-delegate policy here.

| Matched request count | Direct | Hybrid |
|---|---:|---:|
| Correct slot at the start | 13/46 | 21/46 |
| Ever touched requested object | 22/46 | 26/46 |
| Ever touched protected object | 16/46 | 14/46 |
| Final symmetric alignment for 20 ticks | 0/46 | 0/46 |
| Strict / low-impact | 0 / 0 | 0 / 0 |
| Both instructions strictly successful | 0/23 | 0/23 |
| Independent physics matches | 46/46 | 46/46 |

Even ignoring target identity, neither arm maintained alignment for the final second. Relaxing incidental contact alone cannot explain the floor. The result does **not** establish that delegation is ineffective, that all controllers would fail, or that the model lacks a particular training example. The score has no power to rank these two configurations by strict success. Keep the process evidence and negative result together.

## Recount without a GPU, simulator, model or network

From the repository root, Python 3.10+ standard library. The first command validates the source commitments, the two phases and all pairings, and re-scores raw integer signals for both instruction readings. `--pilot` checks the four initial resets separately; **they are already included in the full result**. The public receipts do not reconstruct original pixels, actions, processor identity or clocks.

```sh
python -B -I -S experiments/shared/codex-369-rua-alignment-authority/read369.py --verify f879e7ac6c3d01081715bb502fedef5e91f32fa090bc4982ff7ffdce7a8750d2
python -B -I -S experiments/shared/codex-369-rua-alignment-authority/test369.py
```

## What was learned and what was fixed

- **Data:** [fit manifest](fit-plan.json), [receipts](fit.json). Main (23 starts) and study (24) contributed 94 previously qualified developer demonstrations, two per start. A shared least-squares motion head per target name × nominal slot averages 5–6 native action trajectories in float64 and emits float32. The visual specialist uses main only: downsample the initial RGB, subtract a local mean, and select the nearest target-conditioned centroid (2–3 examples per slot). No test demonstrator actions, object state, segmentation or reset IDs are policy inputs. The named target is parsed by the fixed instruction syntax. This is a restricted, supervised controller, not arbitrary language understanding.
- **Testing:** All qualified kitchen starts, 24–45 and 47. The original rejected reset 46 stays out. No living starts. Same layout grammar and four familiar objects; the surface is held out from these fitted heads. This says nothing about the pretraining distribution. Six object-pair graphs on one surface are not 46 environments or 46 skills.
- **Brain:** [8B snapshot](../codex-030-benchmark-execution/router8_pin.json), [runtime enrollment](gate.json), [processor](brain369.py), [prompt, slot convention and return trigger](policy369.py). Frozen Qwen3-VL-8B-Instruct on CPU, bfloat16, batch 1, no cache, one 256² front RGB and instruction. A/B/C/D next-token logits select the target slot; action proposals use the same developer-fitted motor heads as the specialist. No test-time demonstration retrieval. Top-two gap below 2 requests delegation; ties use alphabetical order. A slot match is scored against the nominal layout, not a human pixel annotation. The model is not generating raw torques or arbitrary programs.
- **Control:** [host](run369.py), [authority and splice commitments](plan.json). Alternating permission order. A single new image at t=0 is shared between separate processes; no hidden camera or model retry. A granted skill writes from tick 0; from tick 223 return before writing when the public TCP rises 100 mm over its minimum since tick 180, else at tick 255. The brain then uses the current index of its original proposal. This is a feedback guard, **not** a second visual decision. Command selection is checked against precommitted hashes for every possible cut. Every measured segment is replayed in a different non-rendering process and matched on actions, states, unrounded poses/contacts, step count and judge signals.
- **Time:** each arm receives 280 steps at 20 Hz (14 s simulated) and a 120 s control wall ceiling. Acquisition and packet preparation, both sequential round trips, dispatch and physics are charged. Cold loading, startup checks, reset and independent verification are separate. Simulation waits for decisions. Neither the single-read-per-episode protocol nor its wall time is interchangeable with [368’s per-tick camera protocol](../codex-368-rua-contact-parity/README.md), full-body control, official ASPIRE evaluation, continuous-physics Pace or four-permission Open Control.
- **Evidence boundary:** The two deterministic proposals and the initial frame must match across arms. The public archive checks the host’s digests and recalculates the judge; it cannot prove from hashes alone that the claimed actor used its pixels. The experiment's dispatch permit is removed after use. Do not rerun a spent key. New controllers require separate host registration, independent receipts and replay. We do not redistribute the development tapes, model weights or local service configuration.
