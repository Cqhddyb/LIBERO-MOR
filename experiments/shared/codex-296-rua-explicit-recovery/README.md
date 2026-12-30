# At hand-back, should the supervisor retry or leave the object alone?

[Registration](../2026-12-30-codex-296-rua-explicit-recovery.md) · [Connect your own simulator / 中文](portable.md) · [Kit digest](archive.json) · [Question and branch inventory](panel.json) · [Scripted controls](controls.json) · [Model results](card.json) · [Verify](audit296.py)

**Following the words alone is enough for 280 witnessed finishes on 584 hand-backs. It is not enough to handle both first placements of even one instruction.** With the same four physical options, only 107 of the 292 instructions have a witnessed solution for both placements at all. Keep the full 292 and publish this constraint alongside the score. Do not attribute the other 185 misses to a supervisor.

The [earlier supervisor](../codex-295-rua-report-to-repair/README.md) could only *report* an error. Here the participant chooses an executable tool. A single reply specifies two commands: wait or retry the first delivery in the opposite direction, then route the second object to the tray or basket. The user goal is used to write the instruction and judge the result, never to route a chosen tool. Changing the first assignment changes which physical trajectory implements a reply.

## What changed when the model could order a retry?

**Under one option order, the 8B supervisor rescued 22 cases but lost 186 that would have finished by leaving the original plan alone.** In the other three orders it never requested a retry with fresh images. The 2B supervisor chose the letter A on 3,363 of 3,504 distinct transfer inputs. Changing only the menu can therefore make a tool look heavily used or completely ignored. A count of successful corrections without the lost continuations and the menu control is misleading.

The [full table](#all-four-menus-no-best-order-selection) records every order, the unmodified initial selections, failures and the reset-image control. The two supervisors made **new decisions**. Their chosen tools are matched to independently measured paths from the identical hand-back, **not new online episodes**.

## Two different uses

1. **New simulator.** [Run a decision process and two real callbacks](portable.md) with your own simulator. The small kit exercises the complete path with artificial evidence. Each requested and applied action is compared as seven float32 values, and the two returns must occur at ticks 560 and 840. The independent evaluator checks measured relative motion on the same ticks as bilateral contact. No archive is required. The bundled worker and simulator are synthetic.
2. **Archived physical controls.** The [four actions](../codex-293-rua-split-repair/README.md) were individually measured under the same 42-second budget. We can check which answers are feasible without making a model call. An answer later matched against those measurements is **not** an additional rollout. No model responses enter the scripted controls below. The subsequent model comparison uses new decisions on those same branches.

## What the tools permit on the transfer set

| Rule or feasibility check | Single witnessed finishes / 584 | Same instruction, both placements / 292 | Both instructions, both placements / 146 |
|---|---:|---:|---:|
| Always wait; send the second object where the instruction says | 280 | 0 | 0 |
| Privileged state: flip only confirmed misdeliveries, follow the second instruction | 393 | 107 | 20 |
| At least one of the four branches has the required witness | 393 | 107 | 20 |
| At least one branch reaches strict, regardless of witness | 394 | 107 | 20 |
| At least one branch meets the separate low-impact condition | 392 | 106 | 20 |

The first two rules are scripted checks, **not learned agents**. The privileged rule uses just the first object's physical status, not any future endpoint. We simulated its decisions by indexing measured branches. It has no access to that status in the reset-image control and then waits. The last three rows use outcome information and are feasibility counts, not policies or claims that a different skill could not succeed. The development panel is separate: only 3/8 instructions have witnessed solutions on both placements, versus 6/8 with strict alone.

**Why two denominators?** Score the two choices separately from execution. The privileged rule specifies both correct decisions on 582/584 references (two hand-backs unresolved), yet only 393 have a demonstrated physical finish. A missing result is not evidence of a perception error. Conversely, an absolute destination guessed from the text can earn an endpoint without showing feedback use. Keep the same-instruction paired score, the initial state, the two decision components and the endpoint together.

### Question and option controls

Four cyclic rotations put each action in every letter position. The first assignment is hidden in the question. With reset views, both outcomes of the same instruction have exactly the same text and pixels, so they share a single answer. The hand-back view is captured after 280 ticks. Opposite intents have different reset receipts even though the pixels match. Each worker received 96 unique development requests (128 references) and 3,504 transfer requests (4,672 references), checked for overlap with previous orders. Every request has a verified reply, including tied maxima. A single instruction is not eight new tasks because it was presented with four menus and two observation times.

```sh
D=experiments/shared/codex-296-rua-explicit-recovery
python -B -I -S "$D/bundle296.py" RUA-Recovery-Host-296.zip
python -B -I -S "$D/exam296.py" preflight
python -B -I -S "$D/score296.py" controls
python -B -I -S -m unittest discover -s "$D"
```

The last three commands use the repository. A second reader checks the physical ceiling from the individual final-window tick strings, not a sum of success rates. No simulator, camera files or GPU are required for these checks.

## All four menus, no best-order selection

Qwen3-VL-2B-Instruct and Qwen3-VL-8B-Instruct, the [same frozen workers](../codex-284-rua-paired-routers/README.md). Both saw identical ordered images, prompt bytes and tokens on all 96 development and 3,504 transfer requests each. There were **7,200** new replies in total. For transfer, 438 distinct image pairs support 4,672 references per model. The 55 and 94 tied maxima respectively remain invalid; those are counts of unique replies, not reference counts. We did not select an option for them. Data: [2B dev](dev-2B.json.gz), [8B dev](dev-8B.json.gz), [2B transfer](transfer-2B.json.gz), [8B transfer](transfer-8B.json.gz).

**Read each row on its own.** The first seven counts use 584 intent–placement references: 291 correct, 291 misdelivered and two unresolved. Both commands means the correct retry or wait **and** correct second destination. Strict is the final ten-tick predicate and no finger contact. Witness also requires unambiguous support and evidence that the requested objects were transported. Gain / loss compares that witness to the original fixed `keep` branch, *not* to the text-only script or the reset row. Rescue is the subset recovered where the first delivery was confirmed wrong, `keep` failed and reversing both could succeed. A lost witness includes invalid answers, not necessarily a bad movement. `low_impact` is a separate measure in the card.

| Peer | View | Menu | Retry | Invalid | Both commands | Strict | Witness | Gain / loss | Rescues / 113 | Paired commands | Paired + witness | First selection: finish / rescue |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 2B | fresh | 0 | 0 | 0 | 145 | 137 | 137 | +0 / -143 | 0 | 0 | 0 | 113 / 0 |
| 2B | fresh | 1 | 21 | 13 | 149 | 159 | 143 | +0 / -137 | 0 | 3 | 0 | 0 / 0 |
| 2B | fresh | 2 | 584 | 0 | 146 | 203 | 91 | +91 / -280 | 91 | 0 | 0 | 7 / 7 |
| 2B | fresh | 3 | 556 | 28 | 146 | 120 | 24 | +24 / -280 | 24 | 0 | 0 | 22 / 22 |
| 2B | reset | 0 | 0 | 0 | 145 | 137 | 137 | +0 / -143 | 0 | 0 | 0 | 113 / 0 |
| 2B | reset | 1 | 2 | 6 | 146 | 142 | 142 | +0 / -138 | 0 | 0 | 0 | 0 / 0 |
| 2B | reset | 2 | 584 | 0 | 146 | 203 | 91 | +91 / -280 | 91 | 0 | 0 | 7 / 7 |
| 2B | reset | 3 | 562 | 22 | 157 | 97 | 34 | +34 / -280 | 34 | 0 | 0 | 23 / 23 |
| 8B | fresh | 0 | 0 | 4 | 277 | 270 | 270 | +0 / -10 | 0 | 0 | 0 | 63 / 0 |
| 8B | fresh | 1 | 0 | 10 | 272 | 263 | 263 | +0 / -17 | 0 | 0 | 0 | 58 / 0 |
| 8B | fresh | 2 | 102 | 40 | 139 | 137 | 116 | +22 / -186 | 22 | 12 | 7 | 54 / 11 |
| 8B | fresh | 3 | 0 | 15 | 201 | 198 | 198 | +0 / -82 | 0 | 0 | 0 | 35 / 0 |
| 8B | reset | 0 | 0 | 8 | 276 | 269 | 269 | +0 / -11 | 0 | 0 | 0 | 65 / 0 |
| 8B | reset | 1 | 0 | 4 | 282 | 272 | 272 | +0 / -8 | 0 | 0 | 0 | 65 / 0 |
| 8B | reset | 2 | 70 | 24 | 140 | 133 | 121 | +13 / -172 | 13 | 0 | 0 | 63 / 8 |
| 8B | reset | 3 | 0 | 14 | 214 | 209 | 209 | +0 / -71 | 0 | 0 | 0 | 35 / 0 |

* **Paired** columns use all 292 instructions and require both first placements to pass, with or without a physical witness as indicated. Fresh 8B menu 2 passes both commands on 12 instructions; seven have the required witness on both. With reset images those counts are both zero. The remaining three fresh orders also have zero. No model passes any instruction on both placements under all four orders. There are only 107 opportunities where the measured tools could finish both ways. This is a check of feedback use, not proof of general recovery.
* **Changed images, same menu.** In 8B menu 2, fresh imagery gives 29 new correct witnessed outcomes and removes 34 compared with reset: 121 → 116. Seven paired instructions are gained, none lost. Aggregate endpoints fall while paired feedback performance improves. At the same time 40 of 102 retry orders intervene on a confirmed correct delivery. Of 186 lost witnesses versus `keep`, 39 follow retries and 19 are invalid answers. Do not attribute all losses to retrying.
* **Changed menu, same hand-back.** Among 584 fresh references, 545 (2B) and 519 (8B) have valid answers on all four rotations. The same semantic tool survives all rotations on 0 and 75, respectively; 0 and 49 are also correct. Comparing letters alone reverses the meaning of this test.
* **First selection** uses only the original forward-menu first decision on the matching layout from 283/284. Of 292 intents, 282 (2B) and 287 (8B) have measured first assignments; 10 and five have no valid dispatch and none have unmeasured same-bin choices. The last column lists two counts: witnessed finishes on this subset (baseline 113 and 71), then rescued errors among 29 and 60 repairable mistakes respectively. For fresh 8B menu 2, 11 rescues come with 28 losses: 71 → 54. These are separately collected decisions joined by exact identity, not an online run.
* **Time.** Across all distinct transfer calls, worker p50/p95 was 59.14/65.52 ms (2B) and 76.39/81.44 ms (8B). Host wait was 67.30/74.37 and 84.50/90.41 ms, respectively. It includes the worker interval but excludes archive image loading, simulation and grading. Never add the two measurements or use them as a physical-clock rate.

## Recount or supply a new decision worker

```sh
python -B -I -S "$D/audit296.py" verify
python -B -I -S "$D/table296.py"
python -B -I -S "$D/audit296.py" images dev
```

The [second reader](recount296.py) parses literal menu text, recomputes winners from logits and checks tip contacts, goal windows and transport receipts independently. It checks every menu and the all-order intersection. No model, graphics stack or simulation needed. For a **new** worker, only a trusted host with the matching authorized private frames can run this exact image panel. `images` returns the required hash pairs and ZIP entry names, not image content. Follow the [JSONL contract](../codex-283-rua-visual-tool-binding/portable.md); use `audit296.py run dev PROFILE ZIP NEW_DIR WORKER...`, then `audit296.py grade dev PROFILE NEW_DIR/answers.json SEAL`. Repeat on transfer with the same profile and a new ledger. A sealed log can be graded without images. Never borrow the published first assignments for a new participant. The grader cannot certify its checkpoint, independence or an online episode. For your own simulator use the [callback kit](portable.md).
