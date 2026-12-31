# Two objects absent from the small fits: no eligible test start

[Registration and decision](../2026-12-31-codex-340-rua-unseen-pair.md) · [Input receipt](exclusions.json)

We removed every movable A/B object appearing in either the [motion source](../codex-338-rua-crossed-handback/roster.json) or the [vision fit](../codex-339-rua-visual-handover/fit.json) from the first seven Atlas objects. This leaves cream cheese (target) and milk (neighbor). This is **fit-relative** exposure, not pretraining novelty. Both registered living-room layouts reproduced the late stability evidence and passed the visibility check. Neither preserved the intended starting arrangement.

| Layout | Late max shift / rotation, all bodies (ticks 20–30) | Milk max horizontal drift / tilt (0–30) | Milk final slot error | Front ray hits: A, B, plate, basket |
|---|---|---|---:|---|
| 0 | 0.289 mm / 0.216° | 196.277 mm / 31.346° | 183.720 mm | 37, 96, 226, 912 |
| 2 | 0.315 mm / 0.247° | 196.123 mm / 24.798° | 187.880 mm | 15, 119, 231, 922 |

A small change **after settling** is not a small change **since initialization**. Only milk breached the 25 mm, 20° and 35 mm geometry limits. Each of the four required bodies had at least 12 ray hits; this is not an RGB recognition test. Both destinations are excluded together at each start. **Four requests excluded, zero issued; success rate undefined.** No new resets, policy calls, alternative layouts or trial keys. Nothing here estimates an effect of control authority or generalization.

From repository root with Python 3.10+ and NumPy:

```sh
D=experiments/shared/codex-340-rua-unseen-pair
python -B -I "$D/screen340.py"
python -B -I -m unittest discover -s "$D"
```

The reader checks the three pinned 031 input archives, two branches, trace and final-state bindings, five-body gates, recorded decisions, generated texts, seeds and BDDL digests. Request disjointness is checked against 338's four tests and 339's six training inputs and four tests, not against every use of an object in the project. This checks archived reset measurements and fit provenance, not private training data or physics re-execution. Expected canonical JSON digest: `58f58d8fbd8e7de020bf588b415a9c974b1767dbe6b231da0f6968730f4aa786`.
