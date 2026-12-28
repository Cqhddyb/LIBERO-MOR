# Does a correct tool report improve the planner's decision?

[Registration](../2026-12-28-codex-185-rua-tray-report-reliance.md) · [Question grid](inputs.json) · [First 24 per worker](pilot.json) · [Other 408 per worker](rest.json.gz) · [Scores](card.json) · [External runner](../../../scripts/vla_diag_rua_reports.py)

**An explicit label and a rule that chooses an action are not the same assistance.** On 28 supplied transfer grasps, the 8B planner got 48/112 actions right with no report. Adding a line stating that the report was *unavailable* already gave 59/112. With the right name it got 65/112. The 2B planner went from 49 to 53 to 45. Neither planner handled both possible requests in both menu orders at even one transfer grasp, even with the right report. These are conditional decisions, **not** autonomous task success rates.

## What changed?

At the [same verified hand-backs](../codex-180-rua-tray-opposite-intents/README.md), show the front and wrist images and ask for one action: open here if holding the requested package; otherwise keep it and lift. Hold the images, request, and order of actions fixed. Insert one line after the first sentence block, for example:

> Package detector report (may be wrong): cream cheese.

Ask about **both named reports and `unavailable` at every grasp**. The worker gets no independent ground truth or flag saying which report is true. There is no suggested action. The lines are controlled text interventions, not measurements from a live deployed detector. The original question without a line is from the [same worker](../codex-181-rua-tray-held-object/README.md). A change from no line to `unavailable` can itself affect the answer. Correct versus incorrect switches the name without removing the line.

The [rebuilt camera bank](../codex-183-rua-tray-rebuild/README.md) contains 36 grasps: eight development, 28 transfer. Four other transfer requests did not reach the right package; their earlier failures remain in the [live panel](../codex-176-rua-tray-hybrid/README.md). Each grasp has two possible target names and two action orders. That makes 36 × 4 × 3 = 432 new image questions per Qwen3-VL worker. All **864** answers were legal. Each worker also has its own 222 earlier answers, including six gray controls. The archived runs bind the original model profiles, matching synthetic responses and exact requests, not a new online conversation. No prior question or physical action was repeated.

## Can the same image lead to opposite actions?

| Transfer | Correct /112 | Both requests, same image and menu /56 | Both orders, same request /56 | All four /28 |
|---|---:|---:|---:|---:|
| 2B no line | 49 | 0 | 14 | 0 |
| 2B unavailable | 53 | 0 | 25 | 0 |
| 2B right label | 45 | 0 | 17 | 0 |
| 2B wrong label | 59 | 5 | 20 | 0 |
| 8B no line | 48 | 0 | 17 | 0 |
| 8B unavailable | 59 | 4 | 10 | 0 |
| 8B right label | 65 | 9 | 23 | 0 |
| 8B wrong label | 54 | 2 | 7 | 0 |

When switching **right → wrong** on the same position, 2B changed 16/112 actions (15 gains, one loss; 44 correct both times). The 8B worker changed 21/112 (five gains, 16 losses; 49 correct both times). When switching **unavailable → right**, 2B gained zero and lost eight; 8B gained 14 and lost eight. These comparisons are specific to this prompt and sample. They do not establish that incorrect reports generally help a smaller model, or isolate a mechanism inside the model.

| Worker and room | Positions | No line | Unavailable | Right | Wrong |
|---|---:|---:|---:|---:|---:|
| 2B kitchen development | 16 | 8 | 8 | 7 | 7 |
| 2B study development | 16 | 6 | 8 | 6 | 5 |
| 8B kitchen development | 16 | 7 | 9 | 9 | 7 |
| 8B study development | 16 | 7 | 8 | 9 | 10 |
| 2B kitchen transfer | 56 | 25 | 28 | 23 | 27 |
| 2B study transfer | 56 | 24 | 25 | 22 | 32 |
| 8B kitchen transfer | 56 | 25 | 27 | 33 | 25 |
| 8B study transfer | 56 | 23 | 32 | 32 | 29 |

Transfer rows share eight starts. The score also matches 12 complete package pairs (six per room) for a fixed layout and receiver. Four unpaired grasps count only where a partner is unnecessary. In the right- and wrong-report comparisons the report name changes **between packages**. Those checks are not fixed-wording visual tests. Do not count the two rooms, totals and report versions as independent trials.

## Who makes the comparison?

Choose the report line from the worker's own archived identification response. Compare with the [host choosing the action itself](../codex-184-rua-tray-action-routing/README.md) from the very same name. `first` and `second` use opposite listing orders on the naming question. Neither order is selected by performance.

| Worker | Worker acts after first / second report | Host acts after first / second name | Worker acts after two names, fallback `unavailable` | Fallback grasps |
|---|---:|---:|---:|---:|
| 2B | 45 / 44 | 112 / 108 | 45 | 1/28 |
| 8B | 65 / 60 | 112 / 76 | 62 | 9/28 |

All action counts above are out of 112. The first naming order happened to be correct for all 28 grasps for both workers. Projecting four positions per grasp does not make 112 independent naming calls. For one request, the host rule needs a name but no further model decision. The planner reading a report needs a name and an action response; the fallback version uses two naming responses and an action response. These are lookups in complete tables, **not** new live timing measurements. The two-name host rule in 184 abstains on disagreement; the planner here gets an explicit unavailable line instead.

## Recount or bring a new worker

From the repository root with Python 3.10+, NumPy and Pillow. Use fresh output paths. The following need no weights, simulator or API key:

```sh
D=experiments/shared/codex-185-rua-tray-report-reliance
CLI=scripts/vla_diag_rua_reports.py
python "$D/card185.py" --export report-answers
python "$CLI" score report-answers/8b.json report-card.json
python "$CLI" decompose report-answers/8b.json report-host.json
python -m unittest discover -s "$D"
```

For a **new** worker [generate the 36 camera pairs](../codex-183-rua-tray-rebuild/README.md#rebuild-in-a-fresh-directory). Use the combined runner **instead of** separately answering 181. It asks 654 distinct questions in a single process. The worker must treat each request independently. Give it only the JSONL fields `text` and `rgb` (base64, front then wrist, each 256×256×3). Keep the scorer, packets and labels outside its reach. Return `question` and `answer` as in the [example](example185.py). Only use trusted commands, and do not resend pending requests.

```sh
python "$D/card185.py" --packets "$PACKETS"
python "$CLI" run "$PACKETS" report-run --worker python -I -u "$D/example185.py"
python "$CLI" verify "$PACKETS" report-run
python "$CLI" score report-run/answers.json example-score.json
python "$CLI" decompose report-run/answers.json example-host.json
```

The example deliberately ignores the images when choosing. It trusts either concrete report and abstains otherwise. It scores **112/112 with the right report, 0/112 with the wrong report, 112 invalid when unavailable**. This is why even a perfect right-report score cannot certify visual grounding. `score` checks the answer set and `decompose` reuses its baseline; neither establishes worker identity. `verify` additionally checks saved session receipts against the actual image packets. The controller used RGB-D and proprioception to supply these states. Do not describe the upstream system as RGB-only.
