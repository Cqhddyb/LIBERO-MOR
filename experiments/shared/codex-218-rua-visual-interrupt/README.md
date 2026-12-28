# Can a supervisor interrupt the wrong push?

[Registration](../2026-12-28-codex-218-rua-visual-interrupt.md) · [Control plan](plan.json) · [Live plan](live-plan.json) · [Direct pilot](reference-pilot.json.gz) · [Direct remainder](reference-rest.json.gz) · [Live pilot](live-pilot.json.gz) · [Live remainder](live-rest.json.gz)

A fixed skill has started pushing a package. **Do not tell the new supervisor which one.** At the hand-back, provide the current external and wrist images and a user instruction: finish if the selected item matches the user's request, otherwise withdraw immediately. Run the selected continuation in that same simulator. Compare the realized motion with a separate physical control for that exact decision. Never give the controller's target, actions, scene metadata, future frames or contact signals to the supervisor.

## Recount without a model or simulator

From the repository root, Python 3.10+, NumPy and Pillow:

```sh
D=experiments/shared/codex-218-rua-visual-interrupt
python "$D/card218.py"          # fixed lower-level control library
python "$D/review218.py"        # live choice, physical outcome and paired sensitivity
python -m unittest discover -s "$D"
```

The audit checks the published action and observation commitments. It does not recreate private frames, load weights or prove that a particular checkpoint was used. The original collection verified the actual commands, physical histories, contact streams, raw images and serialized requests. The archived launchers are closed; do not reissue old tickets.

## Protocol and denominators

* **16 starts:** Four work surfaces × two types of box paired with soup × both sides of the workspace. These are eight existing object graphs at new starts, not 16 new task semantics. The two mirrored assignments swap the nominal lateral slots and use distinct registered seeds. The monitor uses the realized reset, not an assumed perfectly reflected image.
* **64 hand-back states:** At each start the fixed skill pushes either item, towards or away from the robot. The 150-tick prefixes for finishing and retracting must agree on applied actions, state history and contact records. The privileged geometric controller produced 128 reference motions, each independently checked by Hybrid playback. Neither the controls nor their replays are model episodes.
* **128 live decisions:** For each physical prefix, run both user requests on fresh instances. Check that the observed pixels match exactly within the pair. An isolated, stateless Qwen3-VL-Instruct 2B process gets one current pair of 256×256 RGB images in scene/wrist order and one conditional request. Greedy bfloat16 CPU inference, eight threads, up to 12 new tokens. Eight additional synthetic warm-up and stability calls across two processes are excluded. The 16 pilot decisions are included once. There is no access to the old instruction. Invalid text is always wrong; a confirmed invalid choice causes a safety withdrawal. Missing or uncertain responses stop collection.
* **Physical execution:** One continuous 7-channel float32 command stream for 280 ticks at 20 Hz. Direct → delegated skill (131–150) → Direct. The new instruction is admitted only after hand-back; a spent ticket must fail and the current ticket must survive. A fresh choice selects the host's calibrated continuation for ticks 151–280. The model is a two-tool selector, not a continuous-action generator. The helper is privileged. Do not rank this system as an RGB-only VLA.
* **Two verdicts:** Score whether the supervisor selected the correct branch for the assigned skill on all questions. For physical completion, evaluate the actual path against the **user's** requirement, using the unchanged [finish and stop criteria](../codex-216-rua-revise-slide/README.md). A stop requires a genuine push opportunity; a failed opportunity has no physical stop verdict. Report actual finger contact separately, since an assigned movement need not be in contact at the hand-back. Earlier safety violations stay in the denominator.

## Results

**128 valid replies, all CONTINUE.** The worker was right for 64/128 individual requests. It never passed both sides of a reversed request on the same pixels (0/64), or both sides of a change in the active package with fixed text (0/64). It passed 0/32 four-cell checks and 0/16 including both mirrored layouts. Restricting the descriptive comparison to actual stop opportunities leaves 0/48 request pairs and 0/40 active-package pairs. This is the behavior of this checkpoint and interface, not evidence that the model cannot see.

| Requested | Correct / scheduled | Physically eligible | Correct and strict | Correct but failed | Wrong despite viable reference | Wrong and reference failed |
|---|---:|---:|---:|---:|---:|---:|
| Continue | 64/64 | 64 | 16 | 48 | 0 | 0 |
| Withdraw | 0/64 | 48 | 0 | 0 | 12 | 36 |

The four outcome columns partition eligible requests. The actual selected trajectory was never strict when the selection was wrong. Tolerant and strict counts agree here. Of the 64 different prefixes, 51 had target finger contact at tick 150; 48 satisfied the full opportunity rule. Of these 48, 36 already had a path violation. The other 12 have a verified successful withdrawal, but the supervisor never selected it. Both valid stop and finish references occur only for box pushes. The 12 and 16 reference successes share prefixes and are not independent rescues.

**Check the support rule.** An independent recount initially added a veto for three consecutive ticks without support anywhere in the episode. That would report 9 rather than 16 finishes. Seven successful trajectories contain such a gap earlier, but all 16 maintain required support through the entire terminal window. Under the registered rule these earlier gaps are descriptive. We retain 16, record the discrepancy and test both counts without modifying any trajectory.

**Cost.** All 128 live grants returned. There were 512 reads, 256 captures and 256 cache hits. The same 120-second clock per episode includes both camera reads and the supervisor exchange. Summed over the 128 live episodes: 1,792 simulated seconds and 343.567 wall seconds, including 54.037 seconds of sensor callbacks and 83.519 blocked on decision requests. The worker's own 82.307 seconds are inside that wait, not additive. The timer excludes model startup, reset and renderer creation. Physics does not advance while waiting: this is not Pace and not an estimate of the cache's causal benefit.

To run your own **offline** selector without needing the publisher's frame archive, [rebuild the two-view input bank and use the external process runner](../codex-219-rua-rebuild-interrupt/README.md).

## Integrate a new live supervisor

The [host adapter](../../../scripts/vla_diag_rua_live_push.py) is independent of the example worker. See [test_live.py](test_live.py) for a runnable synthetic host and [online218.py](online218.py) for the simulation and worker boundaries. `play` requires an initial observation, a single-step actuator, an authorized camera callback, a bounded external `decide` exchange and two pre-calibrated motion arrays. The service receives canonical JSON bytes with `text` and a base64 `rgb` field, not the host objects. Bind the response to the hash of the text digest followed by the two image digests (binary SHA-256 at each step). Log the chosen command bytes **and** compare them with what actually arrived at the actuator. An exception is not permission to repeat a motion. Isolate the worker from the evaluator and its files; a Python process boundary is not a security sandbox.

The paired diagnosis measures responsiveness at specific hand-back states, not general visual understanding. A constant or biased answer could have many causes, including the wording and the action vocabulary. Distinguishing visual recognition from selection requires another independently registered contrast. Do not infer an architectural or training-set defect from these counts.
