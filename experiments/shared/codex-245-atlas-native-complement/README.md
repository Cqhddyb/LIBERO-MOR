# Can a policy finish both placements, or only one?

The [closed complement](card.json) contains **190 matched requests per policy**.
Both policies received both directions from each of 95 starts. These are 164
conjunctions, not 190 independent skills. Recount the original pilot and all
16 paired shards from this directory, without installing any dependencies:

```sh
python -B -I -S card245.py --check card.json
# 0970bf7a5990acda2ba2338a73eee6e827db339772ca8c119490b60645ad9527
python -B -I -S card245.py   # include separate layer and workspace counts
```

| Observable | MolmoAct2 | TBD-VLA |
|---|---:|---:|
| Strict joint finish | 2/190 | 0/190 |
| Low-impact tolerant joint finish | 2/190 | 0/190 |
| At least one supported local placement, ever | 79/190 | 39/190 |
| At least one supported local placement at the end | 76/190 | 37/190 |
| Bystander finger contact for ≥3 consecutive ticks | 36/190 | 9/190 |
| Both / one / neither direction strict, by start | 0 / 2 / 93 | 0 / 0 / 95 |
| Distinct conjunctions ever strict | 2/164 | 0/164 |
| Retained for 20 more ticks after first confirmation | 2/2 | NA (0/0) |
| Lost by the end among ever strict | 0/2 | NA (0/0) |
| Median wall / blocked time per episode (seconds) | 34.19 / 24.65 | 17.12 / 7.63 |
| Median wall minus simulated time (seconds) | +6.19 | −10.88 |

The two strict finishes were both on floor sorting requests, at different
starts and with different conjunctions. On those two requests only MolmoAct2
succeeded; neither policy finished the other 188. The tolerant and strict
labels happen to agree here, but neither rule implies the other. Local
placement means that a requested predicate holds with direct support and no
finger on that object for ten ticks. It is **not** a weak joint success.
These counts cannot tell whether the other action was attempted or why it failed.

Every episode runs all 560 ticks at 20 Hz in lockstep (28 simulated seconds).
The host can run faster than simulation and still wait on a policy. Blocking
is included in elapsed wall time, not a surcharge. This is not a live Pace
result. The [reader](card245.py) verifies the published chain and event and
clock consistency; it cannot authenticate the private raw streams. Report
this panel separately from 244; do not restore the six camera exclusions.

## What was missing at registration?

[Registration](../2026-12-29-codex-245-atlas-native-complement.md) · [Four-input pilot](pilot.json) · [Input schedule](plan.json) · [Completed 484](../codex-244-atlas-joint-breadth/README.md) · [All 680 designs](../codex-231-atlas-joint-catalog/README.md)

**No rollout is authorized by this manifest.** It checks that the inputs have prior witnesses and matching state and camera records. It reserves names, not devices. It does not certify a policy's runtime, its actual inputs, or any new success rate.

| Missing requests | Paired starts | Already in the 484 under another goal | Requests on coffee table / floor | Distinct conjunctions | Added conjunctions |
|---|---:|---:|---:|---:|---:|
| Plate and second receiver, both assignments | 42 | 42 | 4 / 80 | 82 | 0 |
| Wooden tray and basket, both assignments | 53 | 0 | 26 / 80 | 82 | 82 |

All 42 low split starts already have one same-receiver request. The two assignment changes do not grant a new start. In contrast, 53 two-bin starts would add 82 new joint goals. At registration the 190 requests had **380 distinct unissued keys** for the two registered profiles. See [published receipt coverage](#published-receipt-coverage) for the separate physical evaluation. The six earlier camera exclusions remain excluded. Do not report results for 674 or 680 requests from a registration.

* Keep the exact conjunction. In a plate task `p` means **on the plate**; in a sorting task `p` means **in the wooden tray**, `r` means **in the basket**. Use the compiled instance names and regions. The [plate-only breadth scorer](../../../scripts/vla_diag_atlas_joint_breadth.py) rejects a two-bin task by design.
* Recheck both rendered views and the 30-step reset at the policy host before any action. An old camera digest is not evidence of a newly measured input. Independent replay, 20 Hz lockstep, a 560-tick cap and separate action and wall-clock accounting remain necessary. Do not issue any pending or previously attempted key again.
* The two workspaces have unequal geometric eligibility. These are not a random sample or an OOD guarantee. Compare workspace changes only for matched physical goals.

Check the archived inputs, including a separate BDDL parse and the previous 484-request union, without starting any policy or simulator (Python 3.10+, standard library):

```sh
D=experiments/shared/codex-245-atlas-native-complement
python -B -I -S "$D/plan245.py" full
python -B -I -S -m unittest discover -s "$D"
```

Canonical input digest, excluding a trailing newline: `ebf728d7b3e16e53f80accfc3baf739f2aa0150e82849cdcba707c428430c821`.

## Recount actual receiver events

[Receiver-aware scorer](../../../scripts/vla_diag_atlas_receiver_events.py) · [Archive checks](events245.py) · [Audit receipt](events-full.json)

From the repository root, Python 3.10+ with no packages:

```sh
python -B -I -S experiments/shared/codex-245-atlas-native-complement/events245.py full
python -B -I -S scripts/vla_diag_atlas_receiver_events.py packet.json --request "$SCHEDULED_REQUEST"
```

The first command checks this study. The second scores **one supplied event record**, without issuing an action. Take the request ID from your trusted schedule, not the agent. `packet.json` has just `request` and `streams`. A [two-bin pilot record](../codex-226-atlas-two-bin-witness/pilot.json) illustrates the nested `physical.streams` format; the scorer does not take the entire pilot file. Only paired-catalog sorting, low split, and shared-container requests are accepted by this entry point.

* `streams.atoms`: four 560-character strings (`ap`, `ar`, `bp`, `br`). Bit 0 is the native predicate; bit 1 is direct body contact with that receiver. `streams.fingers`: all five actual instance names, each with a string of 560 masks (0–3). Do not feed these private channels to the policy.
* `streams.collateral` records `contact_ticks` (union of robot-contact ticks), `minimal_effect` and `by_body` with `contact_ticks`, `max_mm`, `max_deg`, `within_limits` for each bystander. The plate is a bystander only on the shared-container task. At most two contact ticks and no body over 10 mm or 10 degrees qualifies as minimal impact. `other_run3` separately counts a run of three consecutive finger-contact ticks across the bystander set.
* `strict` needs both requested predicates and no monitored finger contacts for the last ten ticks. `tolerant` needs both predicates, released targets and minimal bystander impact. Neither implies the other. `strict20` is null without 20 ticks after first strict confirmation. `local.first` and `local.last` require each target's own predicate, direct support and release for ten consecutive ticks, in request order, not scripted action order. These stricter local checks are not additional conditions on native success.

The full check binds all 190 requests, recounts 120 old sorting controls (only 106 in paired scope) and 148 shared-receiver policy records, and compares **only the two local events** in 160 older low split records which lack the five-body streams. No policy was run here. The CLI checks consistency; an independent evaluator must still verify the source, controller, observations, deadlines, motion and replay.

## Native execution preflight (no rollout)

The independent counters above require only Python. The [runtime checks](runtime245.py) and [synthetic exercise](checks245.py) additionally use the local policy stack's Python dependencies. They deliberately have a separate test command:

```sh
python -B experiments/shared/codex-245-atlas-native-complement/checks245.py
```

This exercises both native chunk lengths on generated arrays, **not** a model or physics. All gates, including the release-file check, remain closed in the absence of separate authorization. A successful dry run never permits a new execution. [Execution code](run245.py) binds both directions of a start to the same shard. It compares the first serialized five-channel observation and instruction across policies, retains the native chunk before truncation and checks each submitted float32 byte through the simulator input boundary. It does not attest motor tracking. A 12-tick policy gets 47 queries with 8 ticks used on the last one; a 10-tick policy gets 56 with no truncation. Both receive exactly 560 simulator ticks.

The first camera and 30-step reset checks, worker start, independent CPU replay and warmup are outside the execution clock. Once running, the clock charges inline inference and all interleaved host work, including hashing the already captured inputs. Do not add nested waiting times to wall time again. Never publish the local images, action chunks or state tapes.

## Cross-check the matched evidence

[Independent reader](independent245.py) · [Synthetic comparison](crosscheck245.py)

The separate reader uses only the Python standard library, the registered schedule and **complete** receipt arrays. It recovers the target names, the plate versus tray meaning of the first receiver, and the one remaining bystander from the scene name. For each request it recounts the ten-tick window, observability and retention over twenty more ticks, tolerant end, supported local placements, bystander contact runs and reversed goals. It also checks controller and hardware commitments, full and truncated blocks, initial input agreement, and the nested clock summaries. A later failure does not imply failure in the first twenty ticks. With fewer than twenty future samples, retention is not observed.

Run `python -B experiments/shared/codex-245-atlas-native-complement/crosscheck245.py` for generated controls. It uses the local dependencies but no model or physical run. For a **released** complete pilot use `python -B -I -S experiments/shared/codex-245-atlas-native-complement/independent245.py --pin "$LEDGER"`, where `LEDGER` is the published canonical hash of the joint two-array object. For a released paired shard also pass `--shard 0` through `--shard 15` and use that shard's digest. Missing files do **not** authorize a replay or new attempts. The output contains input and event commitments and query counts, not interim success rates. The reader cannot authenticate raw images, device ownership or physical replay from digests alone; those checks remain mandatory at the trusted host.

## Published receipt coverage

Use the last published **chain** in the [registration log](../2026-12-29-codex-245-atlas-native-complement.md) for your checkout. Do not substitute a digest computed from the files under examination. At the pilot-only checkout `a3b705a` the initial chain is `bb55576de352dd91b0213e0a4dd783017093b15fa754793779ee57856c8b1e42`; the prefix reader is a subsequent addition. For a pilot-only check on a newer checkout, put `coverage245.py`, `independent245.py`, `plan.json` and `native-pilot.json` alone in a fresh directory and run the same command there.

```sh
D=experiments/shared/codex-245-atlas-native-complement
python -B -I -S "$D/coverage245.py" --chain "$CHAIN"
python -B -I -S "$D/test_coverage245.py"  # generated controls only
```

The [prefix reader](coverage245.py) requires both policies and both directions, the pilot and contiguous complete shards starting at zero. `--chain "$PREVIOUS" --append "$PAIR"` accepts exactly the next shard if its independent two-array digest is `PAIR`. The new chain is the canonical SHA-256 of `{parent, shard, ledger}` with `parent` equal to the preceding chain and `ledger` equal to `PAIR`. The reader does not sign, dispatch, replay or score a trial. A missing published receipt can still be in flight or already attempted. Never use these counts for scheduling.

Each request is run once per policy. Two requests share one physical start. A distinct conjunction can occur in several workspaces. The pilot had four matched requests, two starts, four distinct conjunctions and 224 / 188 policy calls excluding probes. Both original receipts and the independent CPU replay checks passed. This does not imply four successes. The prefix reader returns `score: null` even on a complete set. [Full-panel counting rules](summary245.py) have separate synthetic tests. They do not load live receipts. The retained-next-20 denominator excludes late confirmations; endpoint loss counts all confirmed episodes, including late ones. Camera, waiting and control time must not be added to the wall interval a second time.
