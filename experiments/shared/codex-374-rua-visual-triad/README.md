# One-look RUA: direct control, full skill, or delegated prefix?

[Registration](../2027-01-01-codex-374-rua-visual-triad.md) · [Qualified tasks](../codex-373-atlas-distractor-alignment/README.md) · [Offline report](../codex-375-rua-visual-triad-card/triad/report.html) · [32 requests](../codex-375-rua-visual-triad-card/triad/requests.csv) · [Use your own controllers](../codex-375-rua-visual-triad-card/README.md)

**All 11 delegated prefixes returned control; that did not mean the supervisor delegated at the right times.** On 19 requests the direct controller failed and the standalone skill succeeded. The hybrid completed eight of them and did not request the skill on the other eleven. The skill was not universally better: two requests succeeded under direct control but failed under the full skill. The hybrid retained both.

| Result | Direct | Skill | Hybrid |
|---|---:|---:|---:|
| Strict final window | 11/32 | 28/32 | 19/32 |
| Low impact, including strict | 11/32 | 28/32 | 19/32 |
| Initial writer selected correct slot | 11/32 | 29/32 | 20/32 |
| Touched requested object | 16/32 | 29/32 | 23/32 |
| Touched a protected object | 10/32 | 3/32 | 5/32 |
| Strict for the opposite request only | 7/32 | 3/32 | 3/32 |
| Both role reversals correct at the same reset | 1/16 | 13/16 | 5/16 |
| Main / study, strict per 16 requests | 6 / 5 | 12 / 16 | 11 / 8 |
| Independent physical replay matches | 32/32 | 32/32 | 32/32 |

The 16 resets span two surfaces, four surface–object graphs, and four ordered target/reference relations. Opposite instructions and repeated resets are not independent skills. The 12 pilot, 42 main and 42 study episodes are disjoint. Surface totals **include** their two pilot requests. Each episode costs a fresh physical reset, two endpoint calls, 280 native writes and an independent non-rendered replay. The upper and lower proposals, image, public x and initial state must agree across the three real runs for each request. No action from an unexecuted proposal is scored as a trial.

### Paired differences

- Direct → Hybrid: 11 retained, **8 gained**, 0 lost, 13 failed both. The net difference is +8 per 32 requests, or +25 percentage points. Whole-reset empirical bootstrap interval: [+4, +12] net successes. There were 11 grants, 9 with different commands, 9 slot corrections, and 8 actual task rescues. All 11 hand-backs used height feedback; zero hit the hard cap. No contact was measured on the last delegated tick in those 11 episodes.
- Direct → Skill: 9 retained, 19 gained, 2 lost, 2 failed both. Net +17 [+10, +24]. Skill → Hybrid: 17 retained, 2 gained, 11 lost, 2 failed both. Net −9 [−15, −3]. In 30 requests at least one **full** proposal succeeded. This observed union is not a realizable oracle; a hybrid can use a different suffix. Here no hybrid-only success occurred. The three original arms did not force a grant on every withheld request. A [separate post-hoc intervention](../codex-377-rua-delegation-counterfactual/README.md) subsequently executed only the 13 missing, non-identical splices: 11 rescues and 2 losses. Those controls are not part of the 96-run comparison.
- Each arm accumulated 448 simulated seconds. In Direct / Skill / Hybrid order, cumulative controller wall was 190.485 / 191.087 / 190.621 s; both sequential worker waits accounted for 41.657 / 40.424 / 41.975 s. Charging both endpoints matches the protocol, not identical elapsed times. Physics stops while workers run. These are not latency estimates for a skill deployed alone.

### Exactly what is compared

The [8B endpoint](brain374.py) uses frozen Qwen3-VL-8B-Instruct and a single RGB image to choose one of four relative slots by next-token scores. The [specialist](policy374.py) uses target-conditioned visual prototypes, fitted from 32 development images only. Both parse the target from a fixed text template, use the same measured initial `robot0_eef_pos[0]` to choose between two calibrated motor banks, and issue 280 × 7 little-endian float32 OSC actions. No segmentation, task ID, goal geometry or truth slot is sent. The [development split](training.json), [visual/motor commitments](fit.json) and [enrollment](gate.json) are fixed. The previously frozen upper prompt contains an obsolete instruction to ignore a mug. The new distractor is **not** a mug. This potential confound was left unchanged; this is not a causal diagnosis of the checkpoint, architecture or pretraining.

Only Hybrid honors an upper logit margin strictly below 2 as a request. The specialist then owns a prefix; from tick 223 the measured hand rising 100 mm above its lowest level since tick 180 triggers hand-back, with a hard ceiling at 255. The upper continues its original proposal at the same index. This is a feedback guard, not visual replanning, arbitrary program generation, a third-party benchmark score, or a repair of the earlier kitchen experiment. The [runner](run374.py) uses 20 Hz stopped simulation, a 120 s control wall and one camera capture per episode. It checks the actual input and action bytes on the host, and independently replays full state, contact, raw measurements and feedback.

### Recount on CPU, no checkpoint needed

```sh
python -B -I -S scripts/vla_diag_rua_triad_card.py --example --verify experiments/shared/codex-375-rua-visual-triad-card/triad
```

The [offline reader](read374.py) checks the registered [roster](plan.json), [splice table](mix.json.gz), [pilot](pilot.json.gz), [main remainder](main.json.gz) and [study remainder](study.json.gz). The card checks independent phase pins, recalculates verdicts and compares all 96 to that reader. This reproduces the receipt audit, not the simulation or model calls. Private frames, native action bytes, model weights and host details are not distributed. All physical keys are consumed; no execution release remains.
