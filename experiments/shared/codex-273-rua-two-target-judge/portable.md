# Can your evaluator judge two placements? / 双目标裁判自检

**Run the included adapter first.** Check the ZIP checksum against the separately published digest, extract to a clean folder, then run from that folder with Python 3.10+ (standard library only):

```sh
python -B -I -S check_host.py
```

Expect two separate JSON lines, `boundaries` (15) and `controls` (700), each with `ok: true`. This tests the **example**, not your host. Work in a fresh copy and replace `verdict(goal, ticks, measurement)` in `example_host.py` with your independent evaluator. Run the same check again. The callback receives no ticket, reference verdict, agent declaration or selected skill. Do not mutate its arguments, change the pins or use the reference implementation in the callback. Exit code 2 with a mismatch report means that at least one verdict differs. Treat malformed inputs and all other execution errors as failed checks.

## What goes into the callback

* `goal`: final user requirement. `ap-bp` / `ar-br` put both items in the wooden tray / basket. `ap-br` / `ar-bp` split them. A and B are distinct objects. Each complete trajectory has 560 physical ticks. Here the geometric controller moves A first, then B, 280 ticks per segment. The endpoint rule does not assume either movement succeeded or require this order.
* `ticks`: for a truncated task return `(None,None,None)`. No terminal measurement is supplied. Never infer a negative from a missing endpoint.
* `measurement['atoms']`: `ap`, `ar`, `bp`, `br` in one-based tick order. In each 560-character string, add 1 for a native containment predicate and 2 for direct object-to-destination contact. This does not measure supporting force.
* `measurement['fingers']`: 560-character strings with bits 1 and 2 for contact by either monitored finger; 3 means both. `a,b` are the targets, `p,r` are the tray and basket, `x` is the bystander cup.
* `measurement['others']`: `x` plus any **unused** bin. Each has direct robot `contact_ticks`, peak `max_mm` displacement and peak `max_deg` angle from handover over the full motion. `measurement['other_union']` counts ticks with any such contact **once**, not once per object. These are evaluator measurements; their origin cannot be authenticated by this file.

## What to return

Return a tuple of three Python booleans (not integer flags), in order. Never accept an earlier ten-tick window as the terminal one.

1. `strict`: both requested native predicates true on **all** final ten ticks and no monitored finger touching **any** of the five bodies in that window.
2. `tolerant`: same predicates, both targets finger-free over that window, at most two bystander robot-contact ticks in union and each bystander within 10 mm and 10° (comparison tolerance 1e-9). This is not a superset of strict.
3. `synchronized`: both requested native predicates **and** direct contact of each target with its destination and no monitored finger touching either target, over the same final ten ticks. This is a local diagnostic, not a replacement for strict.

For a disconnected or non-Python integration, produce the same JSON structure as `example_host.py`, preserving every ticket and its order. Use a new output path. Example:

```sh
python -B -I -S example_host.py boundaries.json replies.json
python -B -I -S vla_diag_rua_pair_judge.py boundaries.json --pin 84ab60d2837f1a80bea6b6d2ea177b576b7815c8d91dcefcdd6a0b498f522a65 --check replies.json
```

For `controls.json` use `b9ca1c4bde326e205732ae8abbe85882ff6d14c0a084743e25d064afcec1ba66`. A pin is SHA-256 of sorted compact ASCII JSON with no line terminator. Synthetic tests include 13 complete and 2 truncated tasks. The 700 controls reuse geometric demonstrations at 175 starts, including unsuccessful ones. Never add these two panels, infer a policy score, show fixtures to an agent, or treat a match on public tests as proof of independent sensing or live execution.

**中文速查**：先验证原包并运行 `python -B -I -S check_host.py`。再复制目录，把 `example_host.py` 的 `verdict` 换成自己的裁判，保留原始测量和检查器。三列依次为原生严格、低影响、双目标局部同步；截短返三个 `None`。按 `ticket` 和 `fields` 查分歧，不只比成功总数。两组分别是合成边界与现有几何控制，均非模型得分。
