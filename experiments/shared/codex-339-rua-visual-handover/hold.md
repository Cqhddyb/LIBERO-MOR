# Does an earlier handback still help if the sensor misses a sample?

[Protocol and keys, steps 07–08](../2026-12-31-codex-339-rua-visual-handover.md) · [Clean trials](README.md) · [32 paired receipts](hold.json.gz) · [Audit card](hold-card.json) · [Reader](read_hold339.py)

**中文结果**：正常反馈和缺一次反馈时，整窗委托 C 与半窗可接管 D 都是 3/4。连续缺两次反馈时，C 为 2/4，D 仍为 3/4。差值只来自换位后的篮子任务。两方在第 170 拍都发出接管请求；D 当拍接手，C 必须等到 180。两组交还都没有丢失，但终点不同。主比较 D 与它自身的正常反馈对照并没有得失。不能把这一个条件下的差异写成“反馈丢失提高了成功率”。

## Same actors and starts, one held scalar

We reused all 16 clean trajectories. We did not repeat them. At 20 Hz the actors query every ten ticks. We withheld only hand **y** at the indicated queries, carrying forward the reading at decision 140. Both actors received the same altered packet without a missingness flag. All other readings, both cameras, instruction and the simulator remained live. Each condition used the same two starts, two destination requests per start and four permissions. No target labels or privileged poses went to the actors. These are post-hoc, paired controller checks, **not** 48 independent tasks or measurements of a foundation model.

| Missing y at decision | A visual direct | B fixed | C full-window | D midpoint allowed | First direct request, swapped | First direct writer C / D, swapped |
|---|---:|---:|---:|---:|---:|---:|
| None (reused) | 4/4 | 2/4 | 3/4 | 3/4 | 150 | 160 / 150 |
| 150 only (0.5 s old) | 4/4 | 2/4 | 3/4 | 3/4 | 160 | 160 / 160 |
| 150 and 160 (up to 1 s old) | 4/4 | 2/4 | 2/4 | 3/4 | 170 | 180 / 170 |

Decision ticks are zero-based, before execution. C commits to a writer for 20 ticks; D can reclaim the next ten at the midpoint. With one held packet the request moves to an ordinary window boundary, so all four C/D command pairs are identical. With two held packets the request again lands at a midpoint. A switch is possible, not necessarily helpful.

- **Primary, D against itself.** For each dose: three joint successes, one joint failure, no gains in one failure opportunity and no losses in three success opportunities. D preserved its sole clean gain over B (swapped basket, 1/1). The command stream nevertheless changed for both swapped requests after tick 149.
- **Secondary, C versus D.** On the two-packet hold, the basket pair shared its first 170 commands. At decision 170 both saw a +190.88 mm y displacement from decision 140. Writer, command and state first diverged at index 170. The actual writer differed for 10 ticks, commands for 40. C never reached a strict streak. D reached it at step 257 (one-based), retained it for 20 steps, and ended with direct support. The exchanged plate also changed (14 commands) but neither succeeded. Both original-layout requests passed. Thus C→D gave one gain out of two failure opportunities, zero losses out of two success opportunities.
- **Controls.** Both A and B retained every clean action and endpoint under both doses. For C the longer gap lost one of three clean successes with no gain. Neither dose caused the swapped plate to count as success merely because it no longer reached the wrong container. In each new condition only B on that plate task triggered the other-object three-tick flag (nine contact ticks).

## Verify the measurement before interpreting the difference

| Item | One missing reading | Two missing readings |
|---|---:|---:|
| Online trials / independent physical replays | 16 / 16 | 16 / 16 |
| Strict / low-impact / first-pass successes | 12 / 12 / 12 | 11 / 11 / 11 |
| Held for the next 20 steps / observable | 12/12 | 11/11 |
| Returned grants / issued | 288/288 | 294/294 |
| Returns with more ticks available | 280 | 286 |
| Simulated / control wall seconds | 224 / 87.358 | 224 / 89.097 |
| Camera seconds within packet preparation | 14.384 | 14.246 |
| Combined actor wait seconds within control | 0.293 | 0.309 |

Both conditions included 448 fresh front/wrist pairs and 448 calls to each actor. The control clock includes camera work and actor waits; never add these a second time. Replay, initialization and process startup are outside that clock. The execution order was fixed. Do not attribute elapsed-time differences to the sensor treatment or extrapolate to live deadlines.

During acquisition the host reconstructed each delivered input using the live state vector and the front/wrist commitments, replacing just bytes 4–7 when specified. Independent replay checked every executed command and state, including the hand positions used for reconstruction. It did not independently render the full camera tape. The public reader checks live versus delivered commitments, relative displacements, shared prefixes, command authority, endpoint events and clocks. It cannot recover raw sensors from hashes. Compare *live* inputs across conditions only while the previous commands agree; a matching received packet after different histories need not yield the same proposal.

From a source checkout, Python 3.10+ with NumPy, no robot, GPU or model. **Do not rerun collection.**

```sh
D=experiments/shared/codex-339-rua-visual-handover
python -B -I "$D/read_hold339.py" "$D/hold.json.gz" --seal fdeebcb195da518d74f63ec5dbb5762240ff54b72878297eac38f93eb17e0ca6 --verify "$D/hold-card.json"
python -B -I -m unittest discover -s "$D" -p 'test_hold*.py'
```
