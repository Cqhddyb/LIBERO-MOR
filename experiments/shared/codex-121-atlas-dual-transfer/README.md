# Atlas: reverse the destinations of two objects

[Registration and operational record](../2026-12-27-codex-121-atlas-dual-transfer.md) · [Roster](plan.json) · [Eligibility](admission.json) · [Verified pilot](pilot.json)

At each start give the policy the full sentence for both objects. In the other
arm, exchange which object goes to the plate and which goes to the second
receiver. Do not break the sentence into steps or prescribe the order of
execution. We selected one scene per unordered object pair and non-plate
receiver type from [bidirectional physical witnesses](../codex-120-atlas-evidence-coverage/graphs.json).
There are four workspaces, not 90 independent rooms. Of 90 starts, one was
excluded in both directions by the camera test (83 pixels, 86 required).
The denominator is **89 pairs / 178 distinct conjunctions**. Neither the
witnesses nor the camera checks count as policy trials. The official Core and
sealed evaluation are not involved.

## Verify a publication

```sh
D=experiments/shared/codex-121-atlas-dual-transfer
python "$D/layer121.py"
python -m unittest discover -s "$D"
python "$D/card121.py"
```

The final command exits 2 and withholds scores while any complete shard is
missing. Check the pilot and full partitions by digest, not by counting files
or checking the last line in a log. Recounting uses small receipts and does
not run simulation or load weights. The initial hardware attempt ended before
a usable trace existed. Its [attempt](aborted_attempt.json) is preserved,
not scored. The separate reference platform matches all CPU handovers,
wrist views, segmentation and eligibility. Its front RGB differs on the 23
living-room candidates. [Layer verification](layer121.py) allows only the
committed [front-view differences](reference_front.json); policy responses
must match the [reference profile](reference_profile.json). Do not merge
in results from a different rendering or model profile.

## What the measurements mean

- A lockstep trial is 560 control steps at 20 Hz. Each of 47 policy calls
  receives fresh observations and yields up to 12 executed steps. Record wall,
  simulated and blocked time separately. These times exclude startup, reset
  and independent CPU replay; times summed across trials are not elapsed batch
  times or a deployment Pace test. Device checks at boundaries do not prove
  exclusivity at every intermediate instant.
- Every complete receipt requires a separate action-only CPU replay, including
  every simulated state, contact process, four atomic time series and the clock
  reconstructed from the original timestamps. Raw images and command tapes
  stay private. The public recount checks the bound results, not the raw replay.
- Report ten-step strict, tolerant and first-pass outcomes separately. Strict
  forbids any monitored finger contact in the last ten steps. Tolerant requires
  release of both targets, sustained goal and minimal bystander impact (at most
  two contact ticks, 10 mm and 10 degrees). Neither implies the other. Report
  repeated closes, regrasp and sustained bystander touch. Loss requires an
  earlier strict window; strict20 requires a full 20-step follow-up.
- The [component scorer](../../../scripts/vla_diag_atlas_dual.py) uses a
  three-bit trace per target and destination: predicate, direct support and
  finger contact. Code 3 for ten consecutive ticks is a local placement. Do
  not confuse two separate placements, joint placement or reversed assignment
  with global strict. Compare identical first chunks and whole action streams
  across the paired instructions; a change alone does not prove understanding.

## Execution safeguards

Use a new, authorized environment with the pinned assets and model. Run
`run121.py --profile-only` first, then verify the two-job pilot; the execution
CLI requires a dedicated working root, GPU, worker interpreter, dependencies
and a unique attempt number. An existing job without a receipt stops dispatch.
`chain121.py --run ROOT --start 0 --check-only` verifies the committed pilot
on the experiment host. `--start k` expects exactly the pilot and completed
shards before `k`; starting at 4 only checks the whole run. With execution
enabled the chain never searches for devices, retries a failed command or
removes existing jobs. Each accepted shard contains 22 complete pairs. Never
feed a new model through a worker claiming this model's registered identity.
