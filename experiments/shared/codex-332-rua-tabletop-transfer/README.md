# From four resets to 44 object pairs: register the questions first

[Experiment log](../2026-12-31-codex-332-rua-tabletop-transfer.md) · [Input-only roster](roster332.py) · [Block identities](blocks.json) · [Offline eligibility check](check332.py) · [Separate single-pair pilots](../codex-330-rua-tabletop-paired-peers/README.md)

This is a public development transfer panel. **A roster is not a score.** No position from the four-reset pilot contributes. The roster reuses the [recorded first observations](../codex-318-rua-tabletop-frames/README.md), [physical alternatives](../codex-319-rua-tabletop-controls/README.md) and [previously committed input order](../codex-324-rua-text-baseline/README.md). It is not a training-exclusion claim.

| Unit | Count | Interpretation |
|---|---:|---|
| Ordered object pairs | 44 | Distinct from the one pilot pair; individual objects may recur |
| Resets | 160 | Main 44, kitchen 44, living 33, study 39; not separate rooms |
| First hand-backs | 320 | Two distinct deliveries per reset, tick 280 |
| Positions per participant | 640 | Two instructions per hand-back. All four unconfirmed positions count toward completion |
| Full blocks per participant | 40 | Four whole resets per block; 16 consecutive positions, not a new pilot |

The same instruction under opposite deliveries yields 320 pairs. With B's requested destination fixed, the measured paths require switching between wait and retry on 57 for strict completion (127 with transport evidence). For the same observations under opposed goals, the corresponding counts are 127 and 126. These are physical opportunities, **not** successful decisions. The outcome reader must stay off the participant host. Excluded scene slots remain absent; ordinal indices are not scene IDs.

```sh
D=experiments/shared/codex-332-rua-tabletop-transfer
python -B -I -S "$D/check332.py"
python -B -I -S -m unittest discover -s "$D"
```

The first command rechecks all 1,280 physical controls against the frozen order without starting a model or simulator. The schedule digest is `42287fa1250b987250883b7bccf57c1f13fd36dc162fc9e18d9b5eed44e49026`. The ordered host-question digest is `9cf681cac4856e0d892fe7d202cd275fb61c318c2a94953f94ac3e63bb644b07`. Neither the host questions nor the offline controls may be sent as metadata to the participant. Only protocol text and two authorized RGB views are allowed.

## Transfer enrollment and evidence

The [enrollment script](block332.py) binds each parent to the original CPU participant, relay, communication anchor, complete ordered inputs, block schedule, clocks and protocol. The two parent hashes are `86565b1241432be2df9ad5756d0a6d3ca5da2020ac79ed1736eae5194dec10ff` (8B) and `c0fe8569cbac02f0ffbc3a8cfe39ef4101ad5bc6b9651c1dfd0e21712ee6870d` (2B). A child plan adds the exact global IDs and block commitment. A pilot receipt cannot be relabeled as a transfer block. List the registered plans without a model or simulation:

```sh
python -B -I -S "$D/block332.py" plan 8B
python -B -I -S "$D/block332.py" plan 2B
```

For an isolated organizer installation only, `block332.py prepare NEW_PATH` writes the derived host module to a fresh `host332.py` next to the copied `block332.py`. Its [source](../codex-322-rua-tabletop-participant/host322.py) is pinned. The changes select the transfer roster, identify the panel and check the correct block at each executable check. The actual actions, camera, delivery, replay and collection functions are unmodified. Do not install the offline reference, reader, any historical answers or any other participant in that environment. Separate the participant from the host as in the [pilot protocol](../codex-322-rua-tabletop-participant/README.md).

For each completed block use [the receipt reader](receive332.py) **offline** with its registered plan and the independent final receipt digest. This rechecks the host, eight prefix identities, worker gate, calls and timings, physical proof and replay. It reports accounting, never a partial success rate. No missing or uncertain execution is replaced with a new one.

## Only complete cohorts receive a report

The [full-panel reader](score332.py) is separate from the block checker. It takes an independently recorded, ordered list of **40 unique final receipt digests per participant**. A seal is the SHA-256 of canonical JSON (sorted keys, ASCII escapes, no extra whitespace or trailing newline), not a digest of gzip bytes. An index has the fields `schema` (`transfer-index-v1`), `participant` (`2B` or `8B`), `parent` (above), and `receipts` (in block order 00 to 39). Obtain each digest from the organizer at collection time, never from an untrusted submission. The root contains `8b-00` to `8b-39` or `2b-00` to `2b-39`, each with `ledger.json.gz`, `worker.json.gz`, `receipt.json.gz` and `report.json`.

```sh
# For a completed cohort only, not a progress command.
python -B -I -S "$D/score332.py" "$ROOT" --index "$INDEX" --seal "$INDEX_SEAL"
# Both complete cohorts; always directed from 2B to 8B.
python -B -I -S "$D/score332.py" "$ROOT" --index "$SMALL" --seal "$SMALL_SEAL" \
  --large-index "$LARGE" --large-seal "$LARGE_SEAL"
```

Both accept `--verify saved.json`. A missing block, swapped identity or mismatched receipt rejects the panel. The participant report exposes all endpoints, opportunities on both axes, both-wrong cancellations, coverage by object pair and table, first loss of a feasible continuation, control returns, simulated time, host and worker timing. The comparison checks matched calls in addition to end-to-end gains and losses. Do not combine the two views of the same sessions.

**Why count repeated answers?** The first delivery can be labeled on 318 distinct observations: 158 tray, 160 basket. Two remain unresolved. Each observation is used with two requests. Always saying tray gets 158/318 distinct locations right, but never follows the changed position on both deliveries of a resolved reset. These are physical labels and an artificial check, **not** model results. The full task denominator remains 640 even though only 636 positions have confirmed location. The order, answer mapping and thresholds stay fixed after seeing the single-pair pilots.

## Count independent groups before interpreting differences

The 640 positions cover 44 ordered object pairs. **Only 10 of the 44** contribute any of the 57 strict same-instruction switches required by the physical controls. The opportunities span main 15, kitchen 18, living 10 and study 14. It would be misleading to treat these as 57 independent tasks. This count describes the test, not how a participant did.

The [paired interval reader](stats332.py) keeps all 44 clusters in the resampling frame, including those with zero required switches. It samples 44 clusters with replacement 10,000 times (`Random(33220261231)`), carrying each cluster's surfaces, instructions, first deliveries and both participants together. Within a draw, divide summed numerators by summed denominators. Count empty draws separately. The empirical 95% endpoints use nearest ranks; a zero denominator or fewer than five contributing clusters never yields an interval. The `difference` is 8B minus 2B in proportion units. Counts, per-table omissions and the paired changes are also retained. Object pairs can share individual objects; these intervals describe sensitivity within this panel, not extrapolation to unseen objects.

```sh
# Requires both independent 40-block indices. No model or simulation is run.
python -B -I -S "$D/stats332.py" "$ROOT" --small-index "$SMALL" --small-seal "$SMALL_SEAL" \
  --large-index "$LARGE" --large-seal "$LARGE_SEAL"
```

## First verified transfer block (accounting only)

The [8B block 00 report](receipts/8b-00/report.json) covers indices 0–15 in the remaining panel, not the four pilot resets. Both independent readers verified the same host ledger and worker receipts. This is the first part of one 640-position cohort, not an additional study or a score.

```sh
python -B -I -S "$D/receive332.py" "$D/receipts/8b-00" \
  --plan 17e40f82df9872d67cc3d7fec1ce68f85b3df092dacbf3e79d84ee2a5c9d7e32 \
  --seal edf7fe6adedb294c89a6e47ad2d44a5321241000b4aea9d2561b98afab7b20d5 \
  --verify "$D/receipts/8b-00/report.json"
```

## Full Qwen3-VL-8B-Instruct result · 40/40 blocks

[Complete report](report-8b.json) · [Pre-score index](index-8b.json) · [Acceptance log reader](index332.py) · [Checkpoint](../codex-030-benchmark-execution/router8_pin.json)

**Primary:** 422/640 strict finishes (65.94%). At the 57 same-instruction pairs where success required changing the first decision, both commands and the strict finish were correct on both sides in **39/57 (68.42%)**. Only ten ordered object pairs contribute to those 57. These are paired development cases, not 640 independent tasks or a held-out training split. No second participant is included.

At tick 280 the upper model receives two RGB views, answers where A is and where A belongs, and the fixed adapter retries A on disagreement. At tick 560 it must choose B's destination from fresh views. A tied first answer stops the episode and stays in the denominator. A supervisor selecting among bounded skills is not direct joint control or an unrestricted code agent.

| Criterion | Positions | Both initial deliveries, same instruction | Both instructions, same delivery | All four per reset | Required switch: same instruction | Required switch: same observation |
|---|---:|---:|---:|---:|---:|---:|
| Strict | 422/640 | 111/320 | 113/320 | 18/160 | 39/57 | 113/127 |
| Low impact | 419/640 | 111/320 | 113/320 | 18/160 | 39/57 | 113/127 |
| Transport witnessed | 302/640 | 46/320 | 113/320 | 18/160 | 45/127 | 113/126 |

The first four columns test physical outcomes. The last two require **both commands and outcomes** on both sides of the [precomputed opportunity sets](../codex-319-rua-tabletop-controls/README.md). The sets differ across endpoints. Strict is the task-specific joint goal with no monitored finger contact in the final ten samples. The additional 20-step follow-up succeeded on 422; 0 of 422 ever-complete positions lost completion. The low-impact criterion is separate; not every strict outcome has transport and exclusive support evidence. **120 strict completions lacked that witness**; this does not prove no object moved.

### Where does the gap arise?

- **Readouts.** The requested destination of A was right on 630/640; current location on 374/636 with confirmed labels (187/318 distinct). The four unconfirmed positions remain in the 640. At the 158 resets with both initial placements confirmed, the location answer stayed the same 130 times. Both placements were read correctly on 28. On 320 distinct images the worker answered tray 289 times and basket 31 times. These counts describe answers, not a causal test of visual attention.
- **Actions.** Both initial answers were correct 367 times (298 strict finishes). Another two times both were wrong but the first action was correct (both strict). Of 640 positions, 328 waits, 310 retries and two first abstentions. A retry occurred on 129/318 already correct and 180/318 wrong placements. B was sent to the requested destination on 633/640 (638 asked). On the 133 confirmed wrong placements where retry alone worked at the requested B, the model rescued 116. Recovery coverage and unnecessary retries must both be shown.
- **Measured alternatives.** For the observed retries compare waiting with **the same chosen B**: 116 strict gains and nine losses, but 116 witnessed gains and 129 losses. This uses fixed measured continuations, not a rerun of the supervisor on different images. It cannot diagnose training coverage versus architecture.

| First point at which no tested option remained | No continuation worked initially | First abstention | First choice | Second abstention | Second choice | Finished |
|---|---:|---:|---:|---:|---:|---:|
| Strict | 191 | 1 | 25 | 0 | 1 | 422 |
| Low impact | 194 | 1 | 25 | 0 | 1 | 419 |
| Transport witnessed | 195 | 1 | 142 | 0 | 0 | 302 |

Of 218 strict misses, 191 had no strict success in the four continuations, not necessarily a planner error. The first-loss partition is exclusive: one of two first abstentions was already in the no-path group. Do not equate no path under the measured skills with an impossible task.

| Work surface | Resets | Strict | Low impact | Transport witnessed |
|---|---:|---:|---:|---:|
| Main | 44 | 118/176 | 118/176 | 85/176 |
| Kitchen | 44 | 122/176 | 122/176 | 89/176 |
| Living | 33 | 77/132 | 74/132 | 51/132 |
| Study | 39 | 105/156 | 105/156 | 77/156 |

`by_group` includes each of the 44 ordered object pairs. Surface and object breakdowns reuse the same trial positions.

### Accounting, not a real-time ranking

- 1,916/1,916 issued skill segments handed back on their scheduled ticks (640, 638, 638). The two stops left four segments unissued; they are neither returns nor missing executions. 536,480 control ticks and as many replay ticks. The 1,918 model requests include 320 exact repeats which were not removed from costs.
- 20 Hz simulation accumulated 26,824 s. Summed per-trial control wall time 12,628.366 s includes 1,583.825 s camera and 2,650.691 s blocked. Within that wait, exchange 2,635.977 s includes worker service 2,614.630 s. **Do not add nested clocks.** Total episode wall time including reset, judge and close was 13,682.456 s. No isolated model compute time. Median control 19.765 s; median wait 4.136 s. CPU BF16 with lockstep simulation, not continuous-physics Pace. Setup and separate replay are in `block_intervals_ns`.

### Reproduce the full report only

```sh
D=experiments/shared/codex-332-rua-tabletop-transfer
# Optional history check: requires the original Git history through c13433f.
python -B -I -S "$D/index332.py"
# Requires the full working-tree evidence, no Git history, weights, GPU or service.
python -B -I -S "$D/score332.py" "$D/receipts" --index "$D/index-8b.json" \
  --seal 9d06cd8b2537820e9537657a98b80856ff68925544a31c2d5c625f0c1ce5e309 --verify "$D/report-8b.json"
```

Python 3.14 and 3.10 produced the same canonical bytes (`192ebe31dd9246671ab3f07bf6e99adb84945b110761a3f3da92b89d8d72ea95`). This verifies the complete recorded evidence, not a new rollout.
