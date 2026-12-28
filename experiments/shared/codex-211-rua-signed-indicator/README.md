# Does the camera show a real state change?

[Registration](../2026-12-28-codex-211-rua-signed-indicator.md) · [Signed contract](plan.json) · [Card](card.json) · [Single-site renderer](../../../scripts/vla_diag_rua_lamp.py)

**Do not treat hiding all simulator sites as a neutral preprocessing operation.** Here one of them is the stove's built-in red indicator. It is distinct from a goal overlay. For a comparison fix one camera profile for all participants, including any nested skills and camera cache. Neither profile is a drop-in replacement for the existing benchmark default.

The host replays only the 12 complete controls from [208](../codex-208-atlas-stove-roundtrip/README.md) and [209](../codex-209-atlas-matched-dial/README.md), not the interrupted groups. At ticks 0, 280 and 560, per front and wrist camera, record geometry-only, geometry with just the native burner site, and geometry-only again. Reject drift in the entire replay or either baseline image. Compare RGB **pixels**, not differing channels. Do not draw an indicator from the judge's verdict. Do not expose other sites.

| Camera after collapsing shared prefixes | On: changed views | Changed pixels per on view | Off: changed views |
|---|---:|---:|---:|
| Front | 12/12 | 313–373 | 0/12 |
| Wrist | 12/12 | 217–886 | 0/12 |

36 of 72 recorded comparisons changed. Counting each shared initial view once per start and the active hand-back once per active pair gives 24/48 changed. There are 40 distinct `(camera, baseline RGB, indicator RGB)` triples and only **four starts**, not 48 trials. No new motion or inference. These controls do not test whether the difference helps a model.

The [first protocol](../2026-12-28-codex-210-rua-dial-visibility.md) rejected the first record: native display values are not normalized opacity. It remains closed and unscored. The diagnostic reproduced every original byte. This second, explicitly informed protocol reuses that read once and collects only the eleven missing captures. The raw values were −1 and 2 here. Their signs agreed with the physical state at the sampled instants; neither a positive flag nor agreement at these instants proves visibility elsewhere.

```sh
python experiments/shared/codex-210-rua-dial-visibility/card210.py
python experiments/shared/codex-211-rua-signed-indicator/card211.py
python -m unittest discover -s experiments/shared/codex-211-rua-signed-indicator
```

Public recount checks the rejected read, source motions, prefix identities, view hashes and recorded pixel counts. Recomputing differences from images requires the private archive (`--archive`). The raw action and image streams are not distributed. For a new camera pair use `vla_diag_rua_lamp.compare(baseline, indicator, baseline_again)` on three 256×256 RGB `uint8` arrays. The optional `capture` function is for an isolated single-threaded evaluator only, never for a planner.
