# Adding a policy to the same Atlas tasks

[Registration](../2026-12-29-codex-257-atlas-policy-entry.md) · [Frozen entry audit](entry.json) · [Reference inputs](../codex-236-atlas-native-start-kit/README.md) · [Preview tool](../../../scripts/vla_diag_atlas_entry.py)

**Two policies cover 410 requests; a third has passed the 12-request pilot.** We checked the original 10 Core keys and two more adapter candidates against a six-workspace entry panel. Each start has two opposite instructions. The 12 requests represent six starts and six distinct goal conjunctions. They are included in the 410-request panel, not an additional 12. No score is computed here.

| Policy | Historical execution interval, ticks | Historical inputs besides language and front RGB | Decision for the joint panel |
|---|---:|---|---|
| TBD-VLA | 12 | wrist, proprioception | 410 exact references, including all 12 |
| MolmoAct2-LIBERO | 10 | wrist, proprioception | 410 exact references, including all 12 |
| SmolVLA-LIBERO | 10 | wrist, proprioception | [12 accepted here](#check-what-the-policy-received), 398 not yet covered at this checkpoint. Retain the [external implementation](../codex-030-benchmark-execution/smolvla_external.py); none of its 20 single requests fills a slot. |
| CogACT | 16 | neither | Pin the single-view backend and command conversion. No wrist credit or wrist penalty. |
| π0.5 | 5 | wrist | Require a fixed OpenPI checkpoint, transforms and normalization. The old card does not count proprioception even though the host can send state. |
| π0-fast | 10 | wrist, proprioception | Require a fixed OpenPI config, action codec and statistics. |
| OpenVLA-OFT | 8 | wrist, proprioception | Resolve suite-specific action normalization before any test. |
| UniVLA | 1 | neither | Fix the checkpoint independently of the request. |
| GR00T-N1.7 | 8 | wrist, proprioception | Fix a single backend rather than switching by suite. |
| INTACT-zero | 8 | wrist; **no language** | Closed task index; do not give a hidden task ID. Needs executed-action feedback as well. Not a language-policy score. |
| AVA-VLA | — | not audited on Core | Fix the suite statistics, recurrent history, and attention implementation. |
| Octo-LIBERO | — | not audited on Core | Fix the checkpoint step and statistics rather than relying on a fallback; check actual camera history and reset. |

The input columns refer to [historical cards](../codex-024-b3/README.md), **not** new consumption claims. The last two entries are adapter interfaces only. A policy being callable does not make it eligible. A candidate must pass the device and fixed-response checks, have the same physical start for both directions and submit full evidence including independent replay. For suite-conditioned policies, commit the transfer rule before testing. Do not use ground truth to select a checkpoint, silently fall back to a suite or count multiple specialist heads as separate models.

## Offline use (Python 3.10+, standard library)

```sh
D=experiments/shared/codex-257-atlas-policy-entry
python -B -I -S "$D/audit257.py"
python -B -I -S -m unittest discover -s "$D"
python -B -I -S scripts/vla_diag_atlas_entry.py --part pilot --identity policy.json --claimed attempts.json
```

`policy.json` contains exactly `policy` (pinned 40- or 64-hex revision), `adapter` (64-hex implementation digest) and `reset_seed` (unsigned integer). Use a checkpoint identity that fixes weights, normalization, decoding and all behavior-affecting settings. `attempts.json` is a JSON array of all previous trial keys including incomplete, failed and uncertain launches. `[]` is only appropriate for a verified new identity. The evaluator must reconcile this with its authoritative execution ledger and acquire an exclusive ticket before issuing work. The utility does not grant permission, find missing private attempts, authenticate weights or detect an improperly re-labelled model.

The output is an evaluator-only map of request to trial key. It uses the [original trial protocol](../../../scripts/vla_diag_atlas_joint_coverage.py). The key includes the physical request, prompt, condition, 20 Hz clock, 560-tick horizon and identity. It does not change with shard, host, label, kit or row number. A single overlap blocks the preview; do not regenerate a full batch after the pilot. Preserve pilot receipts, validate them and register **only** the unclaimed complement. A different observed reset or camera is a failed input check, not a reason for a new key.

## Recount the CPU reset preflight

[CPU measurements](cpu.json) · [Checker](reset257.py)

```sh
python -B -I -S scripts/vla_diag_atlas_native_kit.py --part pilot --out native-pilot
python -B -I -S experiments/shared/codex-257-atlas-policy-entry/reset257.py native-pilot --read experiments/shared/codex-257-atlas-policy-entry/cpu.json
```

On a separate simulator installation the full 30-tick state commitment and last state matched for 12/12, including both assignments at all six starts. The command checks the recorded evidence, not the physics. In a trusted fresh runtime `--measure NEW_PRIVATE_DIRECTORY` instead of `--read ...` executes one CPU-only reset per direction. Require a verified stack, matching assets, no visible GPU and a reservation that does not repeat a dispatched trial. This check alone gives neither camera parity nor a model score.

**A passing CPU check was not sufficient.** On the first alternate rendering stack, the two main and two kitchen directions matched, then the first living-room external image differed. The wrist image and every state commitment still matched. The checks stopped before loading a policy. No other direction on that stack was evaluated. The hashes cannot measure pixel distance or indicate why the images differed.

```sh
python -B -I -S experiments/shared/codex-257-atlas-policy-entry/refusal257.py native-pilot
```

The [five observed inputs](camera-layer-a-partial.json) are a **rejection record**, not a model result. Keep skipped, mismatched and measured views separate. Never relabel an incomplete panel as a smaller successful one.

## Check what the policy received

On the reference rendering stack, the [first pair](pair-b.json) and [other five pairs](suffix-b.json) passed. The runner compared the **actual first policy packet** with the two admitted RGB hashes before querying the policy. Each block contained ten seven-dimensional commands. Bytes sent to the simulator matched all 672 policy blocks. A separate CPU process replayed the commands and checked all 6,720 ticks. This is a transport and measurement check, not an endorsement of the policy's choices.

```sh
# Use native-pilot from the kit command above. Do not execute code supplied inside an unknown kit.
python -B -I -S experiments/shared/codex-257-atlas-policy-entry/independent257.py native-pilot
```

The [independent reader](independent257.py) rebuilds the keys and checks the two pinned ledgers without loading an adapter. Its [shared checks](../../../scripts/vla_diag_atlas_receipts.py) compare state, image and action commitments, consistency of the final predicates with the placement streams, bystander limits, retry flags, and timing windows. This **does not** replay private commands, verify a checkpoint, reconstruct every finger contact or certify the original host. For another policy, provide independent commitments and a trusted runner. Do not substitute a different receipt for a refused input.

| Clock over the 12 full horizons | Seconds |
|---|---:|
| Simulated, 20 Hz | 336.000 |
| Elapsed during control | 303.798 |
| Blocked in policy calls, already inside elapsed | 185.792 |
| Elapsed minus simulated | −32.202 |

All twelve differences were negative despite positive waiting. The simulator can advance faster than real time between synchronous calls. Report the signed difference **and** blocking waits, never `max(0, elapsed - simulated)` as query time. These are paid waits in a lockstep loop, not a 20 Hz deployment score. Reset, startup, warm-up and independent replay are outside the measured control interval.
