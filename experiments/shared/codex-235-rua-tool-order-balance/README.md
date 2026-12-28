# Does tool order change the cost of a hand-back?

[Registration](../2026-12-29-codex-235-rua-tool-order-balance.md) · [New questions](plan.json) · [Pilot](2b-pilot.json) · [Remaining replies](2b-rest.json.gz) · [Six-order decisions](2b-actions.json) · [Physical comparison](2b-card.json) · [Standalone runner](../../../scripts/vla_diag_rua_order_balance.py)

**Keeping HOLD first, the same supervisor got 22/46 strict outcomes under both menus. One order selected zero additional skill calls; the other selected 244.** When SAME stayed first, the gain of one strict success concealed two improvements and one regression on different returns. Measure which requests changed, not just the difference between two totals.

Each comparison holds the two images, user request, tool descriptions, decode settings, checkpoint and available actions fixed. Only the last two words **in the final list** exchange places. HOLD keeps the last gripper sign with zero arm increments. SAME and SWITCH request a fresh instance of the previous or alternate controller. All three continue the same physical state for 280 ticks. The two possible learned controllers require 24 (TBD-VLA) or 28 (MolmoAct2) lower-level queries per retry.

| First option | Last two, before → after | Changed choice / 46 | Strict before → after | Gains / losses | Selected skill calls before → after |
|---|---|---:|---:|---:|---:|
| HOLD | SAME, SWITCH → SWITCH, SAME | 9 | 22 → 22 | 0 / 0 | 0 → 244 |
| SAME | SWITCH, HOLD → HOLD, SWITCH | 21 | 22 → 23 | 2 / 1 | 24 → 564 |
| SWITCH | HOLD, SAME → SAME, HOLD | 0 | 27 → 27 | 0 / 0 | 1,196 → 1,196 |

* With SWITCH first, Qwen3-VL-2B-Instruct always switched. Across **all six** orders, no return kept a fixed action or a fixed displayed position. A first-position-only description is therefore insufficient. Across the 13 distinct gray-image instructions, none changed when keeping the first option fixed. This does not identify visual reasoning or an architectural cause.
* When switching pictures between opposite outcomes of the same request, the number of changed choices out of 23 pairs was 0 → 7, 1 → 10 and 0 → 0 in the three rows. A changed choice need not be correct. No physical branch is assigned to a gray input.
* Across menus, 20 returns were strict every time, 18 never, and 8 sometimes. Uniform averaging gives **143/276 = 51.8%** and **3,224/276 = 11.68** selected skill calls per return. These are repeated decisions on 46 returns, not 276 independent trials. Strict requires the requested predicate with no monitored finger contact in all ten final ticks. Adding direct support did not change these counts.
* This is a conditional join to the [three independently measured alternatives](../codex-199-rua-crossover-retry/README.md), not new online episodes or deployment latency. The initial arms were selected for opposite outcomes; [the earlier device exclusion](../codex-197-rua-reoffer-at-return/README.md) still withholds pair 21. The remaining 23 paired requests cover 22 distinct starts. No complete 48-return score exists.
* The [old three menus](../codex-232-rua-conditioned-delegation/README.md) supply 177 responses. The other three add 138 real and 39 gray questions, all valid, using the same greedy CPU worker. New worker time was 128.587 s inside 155.098 s of host waiting, including startup. Calls in the table are selected from measured continuations, not additional calls made by this audit. No matched six-menu 8B comparison is available.

## Verify

From the repository root on Python 3.10+. The first command needs only the standard library. It reconstructs the question text from the original scene and goal, matches the image and question commitments, and counts selected continuations from the published fork records. It does not re-run the model, images or physics. The other commands also require NumPy and Pillow.

```sh
D=experiments/shared/codex-235-rua-tool-order-balance
python -B -I -S "$D/independent235.py"
python -B "$D/actions235.py" 2b
python -B "$D/card235.py"
python -B -m unittest discover -s "$D"
```

## Run on your own returns

Use the [paired schema and RGB layout](../codex-193-rua-portable-return-panel/README.md#replace-the-material-and-the-worker) with 280 initial ticks. Supply two independently verified returns per user request: a clear success and a clear failure. For physical comparisons separately freeze the [three measured alternatives](../codex-199-rua-crossover-retry/README.md#recount-or-supply-your-own-measured-branches) **before** collecting outcomes. The `motion` key must match the branch plan's `parent`. Keep the source identity, plan and all evaluator files away from the worker. The JSONL process interface is not a security sandbox.

```sh
V=scripts/vla_diag_rua_order_balance.py
PIN=$(python -I -S "$V" freeze my-returns)
FORKS=$(python -I -S scripts/vla_diag_rua_crossover.py freeze my-forks)
python -I -S "$V" run my-returns --pin "$PIN" --out fresh --worker python -u my_worker.py
# No new worker questions; run only after all three branches are verified for every state:
python -I -S "$V" score my-returns --pin "$PIN" --answers fresh/session/answers.json --out checked --forks my-forks --fork-pin "$FORKS"
```

Use a **fresh worker and new directories**. `run` asks all unique six-order questions; do not use it to extend a previous three-order run. The worker receives `text` and base64 `rgb` (front then wrist, 256×256 RGB each), and returns `question` and `answer`. The [always-first fixture](first235.py) demonstrates the wire digest and should give 100% fixed position, not a model result. `score` without the two fork flags only verifies choices. An invalid real reply withholds the affected menu's physical totals, its paired contrast and the six-way average. Missing or uncertain packets stop collection: do not retry them.
