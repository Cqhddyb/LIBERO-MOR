# Equal success rates, different mistakes in the same four requests

[Registration](../2026-12-31-codex-338-rua-crossed-handback.md) · [Physical receipts](physical.json.gz) · [Diagnostic card](card.json) · [Recount](read338.py) · [Four permissions](../../../docs/vla_diag_rua_open_control.md)

**Direct and Fixed each passed 2 of 4 requests.** Direct changed its commands with the instruction but repeated each command sequence after the containers exchanged positions. Fixed repeated one sequence for all four requests. Neither controller used vision. A higher score on one of the two layouts would not show visual grounding.

**中文结果**：目标始终是字母汤罐头。直控在原布局能听指令分盘和篮，换位后两次都放反；固定技能在两个布局都只走同一路，恰好各对一次。两者严格成功率都是 2/4。半窗接管让两条轨迹都提前 10 拍改令，却没有多救回任何一次。这是同一对控制器的权限对照，不是四个学习模型，也不是通用接管收益。

## Read across a row before comparing totals

`plate` and `basket` below mean the object satisfied that placement with direct physical support for all ten final ticks. **Bold** means strict success on the user's requested goal. A dash means neither placement held throughout that window, not a missing arm. All 16 arms had a confirmed two-finger grasp at tick 86 (one-based) and no finger contact with the target in the final window.

| Layout | User asks for | A · Direct | B · Fixed | C · Hybrid | D · Takeover |
|---|---|---|---|---|---|
| 0 | plate | **plate** | basket | — | — |
| 0 | basket | **basket** | **basket** | **basket** | **basket** |
| 2 | plate | basket | **plate** | basket | basket |
| 2 | basket | plate | plate | plate | plate |
| Strict / 4 | | **2** | **2** | **1** | **1** |
| Both requests on one start / 2 | | **1** | **0** | **0** | **0** |
| Same request across both starts / 2 | | 0 | 0 | 0 | 0 |

Low-impact and first-pass counts equal strict counts **here**. They are different checks. Of six strict successes with an observable follow-up, six held for the following 20 ticks. No other arm had a first strict streak. The swapped-layout Direct plate request also had 12 ticks of robot contact with a non-target, non-receiver body. Other-body contact need not imply task failure by itself.

## Who took control, and what did that change?

Each actor proposes ten fresh commands from one shared packet every ten ticks. A always issues the upper proposal; B always issues the fixed proposal. C chooses at each 20-tick opening and keeps the writer for both halves. D may reclaim the **next** ten ticks at the midpoint of a delegated window. It cannot undo a command. Both actors still run on each query in every arm.

- **D against C, paired by request:** one joint success, three joint failures, zero gains and zero losses. The two plate requests triggered real reclaims. For each, the first 150 commands matched. Writer, command and resulting state first differed at zero-based index 150. Writer identity differed for 10 ticks, commands for 40. Subsequent observations need not match. Both basket comparisons had identical commands and states for all 280 ticks.
- At decision 150 on the two plate requests, the hand had moved about +94 mm in y from decision 140. D already switched; C had to wait until decision 160. At that next decision, displacement was about +53 mm in D versus +96 mm in C. That is a motion difference, not a saved placement.
- **D against B:** no gains and one loss. In layout 2, the nominal basket motion actually landed the can on the requested plate. The supervisor treated this direction as a mistake. Both C and D instead ended in the basket. This exposes a *false correction* by this particular direction rule. Switching earlier is not what caused the loss relative to B: C lost it too.

## Why these are controls, not a model ranking

The [physical screen](roster.json) uses only the earlier reset and geometry evidence, not policy outcomes. Of 70 ordered (target, demonstration companion, test companion) triples of non-rim objects, 23 passed. We took only the first eligible triple, in the living room. The two earlier privileged demonstrations had butter as companion. We fitted phase-based actions from the first 280 commands of each. Here the companion was chocolate pudding. Two placements of the containers used different seeds, so this is not an isolated causal estimate of moving a container. The separate [bowl study](../codex-337-rua-placement-takeover/stopped.json) failed qualification and remains unscored.

The [upper controller](run338.py) uses exact instruction matching, local phase, and measured hand y relative to decision 140. On decisions 150 to 200, motion more than 5 mm against the fitted direction latches a request for direct control and triggers proportional correction while still off course. The lower controller uses phase and one nominal basket primitive. Neither uses the images to select a direction. Both always received the current front and wrist views. The two phase policies are trusted callbacks, not separately sandboxed workers, and have no access through the packet to true receiver locations, task IDs, the judge or the other proposal. **Two starts, not sixteen independent test cases.**

## What was timed and verified?

- 16 independent online runs, each with its own separate replay, 4,480 physical steps each way. Each started from the [corresponding verified handover](starts.json). Each arm ran for 280 ticks at 20 Hz, with a 120 s control wall limit. CPU physics, CUDA hidden, native offscreen GLFW; not a claim of CPU-only graphics. The simulator stack emitted a Gym maintenance notice on each initialization.
- 448 fresh front/wrist pairs during control, 448 upper and 448 lower proposals. Of 286 delegated ten-tick grants, 286 returned on time; 278 still had physical ticks left. Physical return, an opportunity to act, a different command and a saved task are four different events.
- Summed over arms: 224 simulated seconds, 121.710 s of control wall time. Camera reads (18.736 s) are inside packet preparation. Actor calls (0.370 s) are inside control time. Do not add these again. Reset, process startup and independent replay are outside this control clock. This is matched-call lockstep, not a real-time deployment test.

## Verify without simulation, weights or network

Use a source checkout from the repository root, Python 3.10+ and NumPy. Retain the seal from the registration result separately from the files being checked.

```sh
D=experiments/shared/codex-338-rua-crossed-handback
python -B -I "$D/select338.py" --verify "$D/roster.json"
python -B -I "$D/start338.py" --verify "$D/starts.json" --seal 4fac4dbe974265cd52cf9bff412a73cbcb8b9a30481c2540447af314504e2f25
python -B -I "$D/read338.py" "$D/physical.json.gz" --seal d2c3504ac09a697e61f9ede824daca19fae019e08ba829b8dbe1b5c361340433 --verify "$D/card.json"
python -B -I -m unittest discover -s "$D"
```

The reader re-scores the recorded per-tick predicates and contacts, checks the return schedule, paired prefixes, timing, controller intent and independent replay commitments. Bystander motion uses the retained maxima, not full poses. The reader cannot regenerate the original pixels, controller parameters or simulator state from hashes. Do not launch acquisition for verification. The 16 tickets have been consumed. For new actors use [the open interface](../../../docs/vla_diag_rua_open_control.md), new registration keys and their own controller-specific checks; do not apply the direction rule to a different supervisor.
