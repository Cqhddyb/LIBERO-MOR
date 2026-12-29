# One SmolVLA identity, 410 native requests

[Registration](../2026-12-29-codex-258-atlas-smolvla-matched.md) · [Protected pilot](../codex-257-atlas-policy-entry/README.md) · [Input kit](../codex-236-atlas-native-start-kit/README.md) · [Frozen allocation](plan.json)

This is the exact continuation of the pilot, not a second run. The six previously measured starts are **not** the first six starts in the full kit. Preserve both original tickets per start, including their pilot-local slot numbers. The matching full-kit indices are 0–1, 84–85, 174–175, 260–261, 330–331 and 334–335. All other pairs stay in full-kit order. There are 205 starts and 180 distinct goal meanings in the whole panel, not 410 independent tasks.

## Reconcile without a simulator, GPU or model

Run from the repo root with Python 3.10+ and choose fresh output directories for the two kit exports. The final command can be repeated on the same read-only inputs:

```sh
python -B -I -S scripts/vla_diag_atlas_native_kit.py --part pilot --out native-pilot
python -B -I -S scripts/vla_diag_atlas_native_kit.py --part full --out native-full
python -B -I -S experiments/shared/codex-258-atlas-smolvla-matched/schedule258.py native-pilot native-full
```

`verified` counts public, internally consistent receipts, including the pilot. **Missing receipts do not imply unused trials.** Keep a separate authoritative reservation ledger, including interrupted or unacknowledged attempts. No offline command is a dispatch authorization. Do not impute failures, pool these observations with older single-goal episodes, or publish an interim success rate.

The [runner](run258.py) accepts only externally granted groups and the original worker, using one fresh policy session per group. It checks each actual reset, both images on the first transmitted observation, the bytes of every action block, and a separate CPU replay. Use `checks258.py native-pilot native-full` with NumPy to test scheduling, permissions and compilation without a policy. These are interface tests, not physical measurements. Group timings include synchronous model waits and are not real-time scores.
