# Which parts of the action interface change a fixed skill's outcome?

[Registration](../2026-12-29-codex-268-rua-motion-channel-factorial.md) · [Plan](plan.json.gz) · [Original and both-channel arms](../codex-252-rua-learned-command-fidelity/README.md) · [Full card](card.json) · [Check your own recordings / 中文接入](portable.md)

**Testing each group separately missed a loss for each command source.** At 15 levels each source had one start with signature `1110`: the reference and both single changes succeeded, but the combined change failed. The two sources need not fail on the same start. Both also tied their own reference success totals. These are fixed-motion interface controls, not scores for a live controller, an agent or a physical robot.

## Compare all four conditions at the same start

Numbers are counts out of **the same 63 starts per row**. Bit order is original, translation only, rotation only, both. A flip is relative to the original on the same request. Joint-only flips are a subset of the joint losses and gains. The last column counts different requests: at least one single change flipped strict, but the joint change restored the original bit.

| Recorded commands | Levels | Original | Translation | Rotation | Both | Both vs original: lost / gained | Joint only: lost / gained | Canceled |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| TBD-VLA | 255 | 8 | 6 | 6 | 6 | 2 / 0 | 0 / 0 | 1 |
| TBD-VLA | 15 | 8 | 7 | 7 | 8 | 2 / 2 | 1 / 2 | 1 |
| MolmoAct2 | 255 | 13 | 13 | 13 | 13 | 0 / 0 | 0 / 0 | 0 |
| MolmoAct2 | 15 | 13 | 15 | 14 | 13 | 1 / 1 | 1 / 0 | 1 |

- **TBD-VLA, 15 levels:** three of four joint flips cannot be seen in either single-group comparison. Two are gains, not failures. The fourth is `1010`: translation alone and both change a success to failure. A fifth start (`1101`) fails only under rotation in isolation.
- **MolmoAct2, 15 levels:** neither single-group intervention loses a reference success. Together they lose one and gain one. One other start passes only the translation condition (`0100`). At 255 levels the strict bit never changes on this sample, but rotation alone removes one bystander three-tick contact event and adds another. Do not infer interface equivalence from an endpoint tie.
- **Process:** at 255 levels TBD-VLA has ten starts that ever reach strict in both the original and joint arms, with identical membership. Final losses after an earlier passed hold increase from two to four. At 15 levels the number of starts with a full follow-up in *all four* arms is nine for TBD-VLA and 13 for MolmoAct2. Missing opportunities are not failed holds.

The summed interaction `both − translation − rotation + original` is +2, +2, 0 and −3 in table order; divide by 63 for the mean change in probability units. Retain the individual bit patterns, since positive and negative terms can cancel. A change in command precision may alter state and contact nonlinearly. A favorable flip does not show that coarser actions help a deployed agent. The group decomposition was registered **after** observing the earlier whole-arm results; it does not independently predict them or distinguish architecture from training effects.

## What ran

We kept the [201 eligibility screen](../codex-201-rua-outcome-blind-holds/README.md), including five excluded pairs. The original 68-start result stays unavailable. For each of two command sources per start we kept the first 120 of 280 commands and every gripper byte. On ticks 121–280 at 20 Hz, change translation (columns 1–3) or rotation (4–6), using the same integer codec as the original whole-arm control. Signed zeros on unedited channels must remain unchanged. Replaying fixed commands after a state change is not replanning or an active decision to hand over.

The 126 original and 252 joint receipts are **reused** across comparisons. Only the 504 single-group controls were new: [pilot](pilot.json.gz) 8 + [remainder](rest.json.gz) 496. Separate processes reproduced 141,120 post-step states from the transmitted actions. Every single-group condition first changed a numerical command and state digest on tick 121, but this did not always change strict. A changed digest is not a physical distance. The public readers check the receipts and rederive process counts, not the private simulator trajectories.

## Offline checks

Run from the repository root with Python 3.10+. The first three commands use the standard library; the last two also need NumPy. `audit268.py` deliberately never reports a score. `card268.py` requires the two readers to agree and the entire panel to be present.

```sh
D=experiments/shared/codex-268-rua-motion-channel-factorial
python -B -I -S "$D/audit268.py"
python -B -I -S "$D/card268.py"
python -B -I -S "$D/independent268.py"
python -B -I -m unittest discover -s "$D"
python -B -I "$D/bundle268.py" RUA-Channel-Factorial-268.zip
```

The [offline kit](portable.md) has 23 files, 524,045 bytes, SHA-256 `cc089d6e83a66da4a1e4431d8032cc7e13730ecae2bb73554a243dfd40d8b0af`, identical for two independent Python versions. Use a new output path. After extracting into a fresh directory:

```sh
python -B -I -S channels.py verify
# Optional: nine separate host logs for one fixed request. No simulator or policy attached.
python -B -I channels.py measure /path/to/nine-logs --mode q7
```

The second command checks what the host decoded and actually applied. It neither authenticates the source of those records nor awards task success. For your own already verified, paired Boolean outcomes, use `scripts.vla_diag_rua_motion_factorial.panel` on a mapping from distinct preassigned request IDs to `{original, xyz, rot, both}` flags. A caller must bind the complete set to its registered roster first; the counter cannot detect a missing entire request by itself.
