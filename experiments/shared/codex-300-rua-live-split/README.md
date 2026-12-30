# Choosing the second destination is not the same as repairing the first

[Run your own supervisor](../codex-301-rua-live-entry/README.md) · [Registration](../2026-12-30-codex-300-rua-live-split.md) · [Development card](dev-card.json) · [Transfer card](transfer-card.json) · [Physical receipts](transfer.json.gz) · [Worker replies](transfer-peer.json.gz)

**At 146 transfer resets the 8B supervisor selected the requested second destination on 583/584 trials. It never retried the first delivery, including 113 cases where changing only that decision could have rescued a witnessed completion.** This is a result for one constrained interface, not a general verdict about the model's visual grounding, architecture or training data.

The host forces the first dispatch. It does **not** let the agent choose a favorable initial path. Each reset has two opposite user instructions crossed with two first dispatches. The agent receives current front and wrist RGB at control return 280 and **fresh** RGB after executing its first answer at return 560. Qwen3-VL-8B-Instruct compares the two literal boolean tokens (`false` 3849, `true` 1866). A tie stops execution; no decoding retries. No initial label, simulator geometry, judge, historical outcomes, or state is supplied to the supervisor. The fixed skills use privileged geometry. The upper policy is stateless. This is online supervision in lockstep, not autonomous direct control, free-form programming, or a deployment-rate score.

| Transfer status after the first dispatch | Positions | Retry | Second destination correct | Witnessed finish | Rescued / opportunities |
|---|---:|---:|---:|---:|---:|
| Already in requested bin | 291 | 0 | 290 | 279 | — |
| Confirmed wrong bin | 291 | 0 | 291 | 0 | 0 / 113 |
| Not confirmed | 2 | 0 | 2 | 0 | — |
| Total | 584 | 0 | 583 | 279 | 0 / 113 |

* **What was physically possible?** For each confirmed misdelivery, hold the requested second destination fixed. Count an opportunity only if the measured retry path succeeds and the measured no-retry path fails. These [four previously executed controls](../codex-293-rua-split-repair/README.md) are read **after** the new execution. They are neither a policy nor a substitute for live execution. Choosing among the four retrospectively could give 393/584 witnessed finishes. Of the 292 same-instruction pairs, 107 have a witnessed path from each first dispatch. The live worker passed **0/292** on both, even though it chose the second destination correctly from both on 291/292. These pairs share resets. Do not count 584 independent tasks.
* **What did the host actually execute?** 584 primary trials, 584 independent CPU replays, 1,168 actual questions, 1,751 complete 280-tick grants, 490,280 applied ticks. Every completed path (583/583) matches its physical control; the remaining second reply tied at 53.25 versus 53.25. Position 267 stopped at tick 560, stayed in the denominator and lost one witnessed finish relative to keeping the original plan. No session timed out or got a replacement. Of 289 first objects stably placed at 560 in complete paths, six no longer met that criterion at 840. This is different from losing an already completed **two-object** task (0/279).
* **Why is low-impact success not a superset?** Strict requires both requested placements and released contacts over the final ten ticks. Witness adds transport and exclusive direct support. Both gave 279/584 (47.8%). Low-impact allows non-target contact but independently caps bystander displacement, rotation and contact time. It gave 278/584. At position 468 the bystander moved 11.64 mm, above the 10 mm limit, despite zero recorded robot-contact ticks. This is not evidence the robot directly hit it. Keep these labels separate.
* **What consumed the time?** Median simulated time was 42.000 s and median control wall time 24.936 s. Paired wall minus simulation had median −17.059 s even though waiting was positive. The two hand-backs cost a median 10.782 s per trial for camera acquisition and verification, compared with 0.191 s blocked on the peer. Across 1,168 calls the worker recorded 88.335 s; the eight concurrent hosts accumulated 134.738 s waiting, including queueing and transport. Wait and camera time are already inside the control wall clock. Summed concurrent durations are not batch elapsed time. The four-start development run used four simulators and is kept separate.

The **same** two questions on the separate 16-position development panel yielded 16 correct second destinations, 0 retries, 0/3 rescues, 6 witnessed finishes and 0/8 both-prefix passes. Neither split is the sealed holdout. The language alone can specify the second destination. Correct routing on this subquestion does not certify visual use. A fixed response on the first subquestion is not proof that the relevant information is unavailable inside the model.

## Verify the published result without weights or a simulator

```sh
D=experiments/shared/codex-300-rua-live-split
python -B -I -S "$D/verify300.py"
python -B -I -S "$D/recount300.py" transfer
python -B -I -m unittest discover -s "$D"
```

The first two commands use the standard library. The tests also require NumPy. The [second reader](recount300.py) reconstructs answers from logits and compares return identities, replay commitments, per-tick predicate/contact streams and matched physical alternatives before consulting the [primary scorer](score300.py). This is not a new simulator rerun or authentication of the original hardware. The online runner separately checked actual simulator input bytes, state and camera reproduction using private tapes; no raw observations or commands are included here.
