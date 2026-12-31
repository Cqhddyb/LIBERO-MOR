# Seeing the right route and recovering it are different tests

[Registration](../2026-12-31-codex-339-rua-visual-handover.md) · [Training proof](fit.json) · [Qualified starts](starts.json) · [Physical receipts](physical.json.gz) · [Card](card.json) · [Control protocol](../../../docs/vla_diag_rua_open_control.md)

**中文结论**：同一套动作基元、指令表和手端反馈，只给上层使用首帧前视图选路。直控 4/4，按文字走原方向的技能 2/4；两种混合模式都只修好换位后的篮子请求，仍放不好盘子。提前半秒收回控制权改变了动作，没有再增加一次成功。这是两个起点上的受控检查，不是四个模型的排名。

On the swapped layout, the upper controller selected both routes correctly **before** moving. That did not mean it could still finish both placements when it inherited the motion of a different controller. Both actors proposed fresh 10-tick blocks from the same current packet. Only the authorized writer controlled the robot.

| Layout | Requested | A · Direct | B · Fixed | C · Hybrid | D · Takeover |
|---|---|---|---|---|---|
| Original | plate | **plate** | **plate** | **plate** | **plate** |
| Original | basket | **basket** | **basket** | **basket** | **basket** |
| Exchanged | plate | **plate** | basket | neither | neither |
| Exchanged | basket | **basket** | plate | **basket** | **basket** |
| Strict / 4 | | **4** | **2** | **3** | **3** |
| Both requests from a start / 2 | | 2 | 1 | 1 | 1 |
| Same request on both starts / 2 | | 2 | 0 | 1 | 1 |

The two named destinations indicate direct support over all ten final ticks. Bold marks strict completion on the **requested** goal. Neither means neither destination held for the full window; it is not a missing run. All 16 trajectories had a confirmed grasp on tick 86 or 87 and terminal release. Low-impact and first-pass counts happened to match strict counts. All 12 strict finishes had the required follow-up and held for 20 ticks. The other four had no first strict streak to follow; their `strict20` is null, not false.

## Compare paired requests, not counts of grants

- **B → A:** two gains, zero losses, two joint successes. All 280 commands agreed on each original-layout request even though different actors wrote them. In the exchanged layout both pairs shared the first 140 commands and then differed for all 140 remaining commands. B went to the other container both times. Changing the route from the start of transport sufficed here.
- **B → C and B → D:** each saved one of B's two failures and preserved both successes. The saved request was the basket. For the plate, the switched trajectories no longer ended in the wrong container but did not achieve the requested placement either. Avoiding a wrong placement is not the same as success.
- **C → D:** three joint successes, one joint failure. The upper controller asked for direct control on both exchanged-layout requests at zero-based tick 150. D got it then; C at 160. At 20 Hz this is **0.5 simulated seconds** earlier. Writer identity differed on ten ticks per request. Commands differed on 15 ticks for the plate, 40 for the basket. At decision 160, hand displacement in y relative to decision 140 was +52.85 mm for D vs +96.12 mm for C on the basket task. Earlier takeover changed motion but saved no additional request. This does not establish that timing never matters.

## What was held out?

The [vision module](vision339.py) learned two nearest centers from six first-frame front RGB images: butter with macaroni, pudding with macaroni, and pudding with popcorn, each in two layouts. Each feature is a channel sum over one 16×16 pixel tile. Holding out one pair at a time gave 6/6 on this small training check. Both test layouts were classified correctly from the front view. With the other layout's first image the route would reverse for each instruction. These are two image decisions, not four independent vision samples. The source reader can check the recorded distance decisions; it cannot reconstruct private images from hashes.

Test: move the alphabet soup can, with cream cheese nearby. Neither graspable item occurred in **this classifier's** training pairs. Both receivers and both layouts were familiar, and the two fitted motion primitives came from earlier privileged demonstrations with the same can and butter. Only the upper actor selected a direction from the first frame. Both used exact instruction lookup and the same measured hand feedback. No worker received the answer, layout index or other proposal through the packet. These were trusted callbacks, not sandboxed processes. This is **not** semantic zero-shot evidence, a foundation-model result or a pure manipulation of layout independent of seed. Do not pool with [338](../codex-338-rua-crossed-handback/README.md): its companion and fixed controller differ.

## Time and provenance

16 distinct online processes, 16 independent physical replays, 4,480 ticks each way; 448 fresh front/wrist pairs in control and 448 calls to each actor. All 286 ten-tick skill grants returned as required; 278 left time for another decision. Control took 120.712 wall seconds for 224 simulated seconds in aggregate. Camera work (18.721 s) is within packet preparation (18.987 s); both actor calls (0.397 s) are within control time, not an extra charge. Dispatch took 101.245 s. Reset, process startup and independent replay are separate. CPU physics, CUDA hidden, native GLFW offscreen rendering. Lockstep timing, not deployment throughput.

## Recount from a source checkout

Python 3.10+ and NumPy. Use separately retained seals. No assets, GPU or policy execution. **Do not rerun acquisition.** The original motor fit required Python 3.10.22 / NumPy 1.24.3. An alternate NumPy build reproduced the command digests but not the floating-point weights and was rejected for acquisition.

```sh
D=experiments/shared/codex-339-rua-visual-handover
python -B -I "$D/train339.py" --verify "$D/fit.json" --pin be0e3f869ec0b9fd470c20579e8912df7435d5c608b952eb9475678aaa3b3142
python -B -I "$D/qualify339.py" --verify "$D/starts.json" --pin 7f48655306cb72d0882b4ebbdd7d0120ab82b71f34eeafe23cf2eb3c450dd6e0
python -B -I "$D/read339.py" "$D/physical.json.gz" --seal 98892e435af22cd768385181aff6adc8c77e6dc7b328718af55655a617c6f5de --verify "$D/card.json"
python -B -I -m unittest discover -s "$D"
```

The offline audit checks the recorded first-frame decision, transport, command prefixes, state and replay commitments, contact, release, endpoint windows and clock arithmetic. It cannot recover the original observations, simulator states or model parameters. Bystander pose checks use recorded extrema. The experiment has no overall participant score.

## Follow-up: missing hand feedback

[Paired timing and placement results](hold.md). With one missing y reading both mixed controllers switched at the same boundary. With two, the earlier switch preserved the swapped basket placement. The primary within-D comparison had no gains or losses. These 32 new trials reuse the original 16 only as references.

## Follow-up: changing the motion demonstrations

[Why the 64-execution comparison has no score](motor.md). Even with independent checks on the executed trajectories, earlier input packets differed on shared action histories. The public negative example reproduces the refusal without rerunning an actor. This does not change the earlier clean or missing-feedback panels.
