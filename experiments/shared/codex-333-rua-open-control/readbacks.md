# Does the host change what a controller sees?

[Protocol and log](../2026-12-31-codex-333-rua-open-control.md) · [Offline verifier](readbacks333.py) · [Acquisition code](collect_readbacks333.py) · [Evidence](readbacks.json.gz) · [Report](readbacks-card.json)

**This checks inputs, not task success.** Before testing a new upper or skill controller, use an independent motion with no policy to distinguish variation across processes from variation when reading the same physical tick twice. Do not evaluate a participant on the second frame or choose a frame after looking at the results.

## Reproduce the measurements from the public commitments

From a source checkout, Python 3.10+ with NumPy; no simulator, model, network or new trial:

```sh
D=experiments/shared/codex-333-rua-open-control
python -B -I "$D/readbacks333.py" "$D/readbacks.json.gz" --seal 2df9e3f26d90e00f6c849bc216643566e8cefebf34216fe156ae84db8dc33ff9 --verify "$D/readbacks-card.json"
python -B -I -m unittest discover -s "$D" -p 'test_readbacks333.py'
```

The verifier regenerates the four requests and the command sequence, checks all 16 identities and their order, compares state digests for all 280 steps within each start, rebuilds every packet commitment from the four channel commitments, and recomputes each contrast from the register. It checks consistency and bounds of same-tick pixel counts; it **cannot** recompute pixels, prove sensor freshness or independently check elapsed time from hashes. Original frames, simulator states and machine-specific paths are not included.

## Design

One living-room environment, two target objects (butter and pudding), two receiver arrangements, one instruction template (plate). Four physical starts, not four rooms or sixteen independent tasks. Following 30 neutral steps, the open gripper moves in a repeating pattern: 10 ticks each in +x, −x, +y and −y, at amplitude 1/32. Repeat seven times. The very first command differs from every earlier control trajectory checked in the [rejected comparison](../codex-339-rua-visual-handover/motor.md). There is no attempt to grasp or score.

Each start has two single-read processes (S1, S2) and two double-read processes (D1, D2). The order is S1,D1,D2,S2 on the original layout and D1,S1,S2,D2 on the exchanged layout. This fixed order does not identify a causal speed effect. Each process warms up with two independent sensor readings. Then every 10 ticks, take a new front/wrist pair. In D, render a second pair without a physics step, keeping the same proprioceptive input. Always use the **first** pair for cross-process comparisons. A difference in either image or in measured state is a result; a change in physical history makes those runs incomparable.

## What changed?

**首读在本次跨进程对照中全部匹配；同拍重读却有两次不同。** 两次均在黄油、布局 0 的前视图，各一像素，最大通道差 3/255。没有物理推进，腕视和本体没有变化。不能因此断定旧实验也只有一像素不同，更不能以差异小为由放宽其他模型的输入一致性要求。

| Registered comparison | Changed packets / comparisons | Changed channels |
|---|---:|---|
| S1 vs S2, first read (primary) | 0 / 112 | none |
| D1 vs D2, first read | 0 / 112 | none |
| S1 vs D1, first read | 0 / 112 | none |
| S2 vs D2, first read | 0 / 112 | none |
| D, first vs second at the same decision | **2 / 224** | front only |
| First vs second warm-up | 0 / 16 | none |
| Last warm-up vs decision 0 | 0 / 16 | none |
| Decision 0 vs historical start | 0 / 16 | compare whole packet and both images only |

The repeated reads differed at `130pD1:210` and `130pD2:100` (ticks start at zero). In each case exactly one of 65,536 front pixels changed; the largest absolute channel difference was 3 and the sum across RGB bytes was 6. There were no wrist differences. All four runs within each start agreed on every post-step state commitment. The four cross-process contrasts reuse the same 112 decision contexts. Neither they nor the repeated frames are independent samples of new scenes.

| Read profile | Runs | Camera pairs during control | Mean wall time per run | Camera time within wall | Simulated time per run | Actor wait |
|---|---:|---:|---:|---:|---:|---:|
| S: single | 8 | 224 | 5.732 s | 1.040 s | 14 s | 0 s |
| D: double | 8 | 448 | 6.722 s | 2.047 s | 14 s | 0 s |

Double-read runs took 0.990 s longer on average (+17.3% relative to S). The camera interval includes image transfer, copying, hashes and integrity statistics in the capture function. It is **part of** control time. Control also includes physics, channel checks and, for D, the pixel comparison. Setup, warm-up and process exit are outside this timer. This is neither a renderer-only timing estimate nor a measured improvement in policy performance. No actor was called. There is no participant score.

**Practical rule:** one decision, one fresh pair, identical immutable bytes for both controllers. Log the delivered channels, rather than taking another image to reconstruct them. A repeated read is a separate observation, not a second witness of the original pixels. This run does not identify the reason for earlier mismatches, or justify any pixel tolerance.

## Applying the check to a different host

1. Choose separate, non-scoring starts and a bounded fixed motion in the host's own command convention. Register seeds, camera order, image size and channel format, observation cadence, simulator frequency, process schedule and clock boundaries **before** collecting data. Use a fresh identity; the published run is spent.
2. Record each applied command and every post-step physical state on the evaluator side. Keep camera reads and [component hashing](packet_channels333.md) inside the wall clock. Double reads are a diagnostic treatment only. Do not read again to instrument normal control.
3. Compare first reads only up to the common action history. Keep same-tick duplicates separate. Reject missing or mismatched physical evidence. Report changed channels even if actions would have agreed. Never average away a mismatched input or revise a failed comparison using a new probe.
