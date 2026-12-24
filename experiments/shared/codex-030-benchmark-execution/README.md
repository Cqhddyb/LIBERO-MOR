# Real-weight user-path acceptance (not a leaderboard run)

This is an example external policy, not a new checkpoint or a second independent team. The policy imports only LeRobot, Torch, NumPy and the standard library. It receives no environment seed, task identifier, simulator state, scores or privileged events. Its own generator is reset to 60500 every episode. The simulator still uses each manifest seed. The resulting scores are **not** interchangeable with native runs using a different RNG protocol.

From the repository root, on an idle GPU with the [self-service environment](../../../docs/vla_diag_quickstart.md) and the complete local `lerobot/smolvla_libero` checkpoint, including its processors and cached tokenizer:

```bash
export SMOLVLA_LIBERO=/path/to/checkpoint
A=experiments/shared/codex-030-benchmark-execution/smolvla_external.py
# POLICY_PY is the interpreter with LeRobot 0.4.4, GPU is a free device index.
python scripts/vla_diag.py check --adapter "$A" --worker-python "$POLICY_PY" --gpu "$GPU" --split core
# Allow the previous process to finish releasing CUDA; do not bypass the idle gate.
python scripts/vla_diag.py run --adapter "$A" --worker-python "$POLICY_PY" --gpu "$GPU" --split smoke --out new-smoke
python scripts/vla_diag.py verify --out new-smoke
# Only after acceptance; use a fresh directory, not the smoke output.
python scripts/vla_diag.py run --adapter "$A" --worker-python "$POLICY_PY" --gpu "$GPU" --split core --out new-core
python scripts/vla_diag.py verify --out new-core
```

To rebuild the **two-episode** published fixture without the model or simulator:

```bash
python scripts/vla_diag.py verify --out experiments/shared/codex-030-benchmark-execution/smoke
```

The fixture contains no images, raw actions or model weights. Verification rebuilds a card from a ledger and replay receipts; it is not another physics replay. Only the smoke pair is represented here. It cannot support claims about a population, architecture, training exposure or real-time pace.

## Joint event pilot: measure progress without forcing a single path

This is a separate, post-hoc development check of the [007 basket event protocol](../codex-007/README.md), **not** a new Core score. Run from the repository root:

```bash
d=experiments/shared/codex-030-benchmark-execution
python "$d/event_audit.py"  # compare with joint_events.json
python -m unittest discover -s "$d"
```

[Source code](joint_events.py) · [Reconstruction](event_audit.py) · [Counts by source, handoff and model](joint_events.json)

For a new compatible trajectory, call `trace(runs, cell, horizon=280)` on 007-format `[length, bits]` events, then `summarize(rows)` separately per handoff. Missing traces are unobserved, not negative. For the [011 forced-drop protocol](../codex-011/README.md), use `horizon=365, drop_checkpoints=...`. Only 235 post-handoff steps count; the controller's grasp is **not** a regrasp. Prefix event hashes, pre-drop lift, ≥50 mm fall, outside-basket check and five final contact-free target frames must agree. The Core C3b perturbation is different and is not mapped to this protocol.

`first_by_phase` crosses first stable grasp identity with the furthest recorded target milestone at failure, or `strict`. Multiple simultaneous objects are `other`; no grasp is `none`. These are observations, not claims about intent or the cause of failure. Each chain transition has its own joint numerator and eligible denominator, with `null` for zero opportunities. Carry means *simultaneous* stable target grasp, ≥50 mm lift and ≤50 mm XY distance to the basket site. A new stable target grasp starts another attempt: a previous carry cannot be joined to a release after that regrasp. `clear_after_carry` requires a later in-basket frame with no monitored finger contact. `chain_strict` requires the final ten such frames to follow a carry from the same attempt. **Official strict success does not require this path.** Lost ten-frame streaks and final in-basket contacts are also counted independently.

Only sources 4–6 have intact diagnostic quartets without the prompt conflict. No new policy runs. Source counts are small; no independence, model ordering or architectural interpretation is assumed. Counts below are per episode; each row begins with the observed denominator.

| Source protocol / policy | n | Target touched | Held | Lifted | Carry | Clear after carry | Chain strict | Actual strict |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| E0 INTACT | 120 | 53 | 53 | 52 | 50 | 50 | 48 | 48 |
| E0 SmolVLA | 120 | 48 | 37 | 36 | 30 | 30 | 28 | 28 |
| E0 OpenVLA-OFT | 120 | 61 | 58 | 58 | 58 | 58 | 55 | 55 |
| Confirmed drop SmolVLA | 36 | 20 | 12 | 12 | 8 | 7 | 7 | 8 |
| Confirmed drop OpenVLA-OFT | 36 | 33 | 26 | 23 | 21 | 20 | 15 | 15 |

- On the same 120 E0 requests, SmolVLA and OFT both failed 64. Of those, 35 differ in first-grasp category and 19 in the target milestone at failure; **36 distinct requests** differ in at least one (not 35 + 19). On the same 36 drop requests the corresponding union is 12/16 shared failures.
- A useful counterexample is [SmolVLA source 6, init 1, swapped_B](../codex-011/diagnostic/smol-6-1-drop.json). After the 130-step prefix, the policy regrasped at 83, lifted at 88, entered contact-free at 186 and reached the first ten-frame streak at 195. It finished strictly without ever satisfying the carry proxy. A benchmark that makes every intermediate proxy a hard prerequisite would misclassify this success. Keep the endpoint, the path and exceptions separate.
- This pilot only supports same-task basket event codes. Existing Core ledgers do not retain every time-varying object pose and contact needed to reconstruct this sequence. Never fabricate those transitions from separate marginal counts or infer a missing training distribution from a behavior label.

## Core ordered-event report (offline)

```bash
python scripts/vla_diag.py stages --out experiments/shared/codex-030-benchmark-execution/smoke
```

[How to read the sidecar](../../../docs/vla_diag_quickstart.md#5-inspect-when-a-goal-was-reached-and-whether-it-held) · [Implementation](../../../scripts/vla_diag_stages.py) · [Tests](test_stages.py)

Unlike the basket-only RLE check above, this works with the standard v1 self-check ledger. It does not reconstruct unlogged events or alter the original card. In the real-weight rebind smoke episode the first goal occurs at step 85, the first ten-clear streak ends at 101, and `strict20` holds. The terminal window still contains four target contact steps. A zero strict outcome here is not evidence that the policy never reached the requested destination.
