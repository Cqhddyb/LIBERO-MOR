# Do four robots get the same recovery as one robot at a time?

[Registration](../2026-12-28-codex-229-rua-live-fleet-parity.md) · [Transfer roster](transfer-plan.json) · [Raw receipts without images](transfer.json.gz) · [Portable checker](../../../scripts/vla_diag_rua_fleet.py)

**Yes for all 32 matched transfer requests in this control.** The deliberate reverse dispatch changed none of the two-view observations, recovery choices, requested or applied commands, hand-backs or simulator state streams. On the normal and blocked sides of all 16 release pairs the rule made different choices. This was not a test in which every robot received the same answer.

| Transfer across four layouts of one living-room object graph | Serial | Four simulators, reversed dispatch |
|---|---:|---:|
| Completed episodes (280 ticks at 20 Hz) | 32 | 32 |
| Confirmed returns / delegated 20-tick blocks | 432/432 | 432/432 |
| Direct ticks | 320 | 320 |
| RGB reads / captures | 512 / 256 | 512 / 256 |
| Median wait at tick 240 | 17.77 ms | 159.50 ms |
| Sum of waits before worker submission | 0.040 s | 7.341 s |
| Sum from submission to dispatch | 0.532 s | 0.860 s |
| Sum from dispatch to resumption | 0.003 s | 0.005 s |
| Sum of episode times / simulated seconds | 75.476 / 448 | 82.613 / 448 |

**Do not bill the synchronization barrier as model inference.** Of 8.206 seconds of combined four-slot waits, 7.341 elapsed **before** submitting the rule-worker jobs. This includes waiting for peers and host-side transfer/checks. The next interval includes process startup, the rule and forced reply buffering. There is no learned inference in either arm. Times are sums over robots, not batch latency, throughput, a causal speed comparison or real-time Pace. All timers exclude loading and reset. No episode exceeded the 120 s safety guard.

All eight waves had four outstanding questions at once: from the last submission stamp to the first reverse dispatch stamp, the intervals lasted 14.87–33.13 ms. The host rejected all 32 wrong-slot probes, 60 prior-episode probes (each tests an old ticket and an old binding) and 64 spent-ticket probes before continuation. The first use of a slot in each split has no previous episode. These injected probes are **not** an estimate of natural failures or evidence of long-duration stability.

The separate development layout contributed [eight matched requests](pilot.json), two concurrent waves, 16 actual episodes and 216 confirmed returns. Neither split adds agent scores or new scenes. The first 240 actions are supplied; only the last 40 depend on a live rule response. Unlike the [deliberately crossed physical control](../codex-228-rua-crossed-physical/README.md), a wrong binding is never allowed to move a robot here.

## Verify your own host

Start with fixed, distinguishable recovery choices, not with a different planner on each robot. Freeze your host’s serial reference and the four-slot schedule before starting a candidate run. Use the [pilot plan](pilot-plan.json) and [pilot ledger](pilot.json) as schema examples. For a strict check of **this** fixture, use the published plans without changes.

```sh
D=experiments/shared/codex-229-rua-live-fleet-parity
python -I -S scripts/vla_diag_rua_fleet.py "$D/transfer-plan.json" "$D/transfer.json.gz"
python -I -S "$D/independent229.py" transfer
python "$D/card229.py" transfer --json
python -m unittest discover -s "$D"
```

The first two commands require only Python 3.10+; the last two also need NumPy and Pillow. `independent229.py` reconstructs the expected branch directly from the [physical tree](../codex-135-rua-physical-action-tree/README.md), without importing the simulator or other project code. `card229.py` also checks the release pins. Use `pilot` instead of `transfer` for the separate development receipts (`pilot.json`, uncompressed). Neither public recount proves the truth of arbitrary submitted logs. In particular, establishing independent processes requires a trusted evaluator, not four labels supplied by a worker.

* For new receipts use `vla_diag_rua_fleet.score(plan, ledger)` or pass two JSON files to the first command. Use `pin(value)` from that module for the canonical plan and trace hashes. Never derive a reference from the parallel candidate. Traces include requested **and** applied commands, simulator states, four ordered observations, the hand-back question, the response, all writer labels and every return tick. Digest and verify raw bytes on the trusted side. Do not expose evaluator files or control authority to the worker.
* All six timestamps in `ns` are offsets from one common monotonic origin per split. No clock synchronization across machines is assumed. A wave has four different registered requests. On even waves run them individually first; on odd waves start with the four simultaneous runs. The four processes persist within each split. Serial execution only uses slot 0. Allocate a new episode, simulator, two-view cache, control window and request binding every time. Retire all earlier bindings, even for the same input bytes. Keep the measured scope and sensor sampling schedule fixed.
* Follow the [live example](live229.py) to enforce one 120-second guard per episode from before the initial camera read through the last pair, including action execution and synchronization. Reset/loading are excluded. Bind each future using [the host routing check](../codex-227-rua-reply-routing/README.md). The forced delivery order is 3, 2, 1, 0. It is **not** the order in which model inference naturally finishes. Stop on any incomplete, late or ambiguous action. A pending ticket is not permission to retry.

### Rerun the physical fixture

Use the [software EGL setup and rebuilt bank](../codex-139-rua-clean-rebuild/README.md#generate-new-sensor-bytes-and-motion) on Linux and keep its environment settings. `WORK/bank` must pass `verify`. No prior private tapes or learned model are necessary. Run in a fresh private output directory.

```sh
D=experiments/shared/codex-229-rua-live-fleet-parity
python "$D/plan229.py"
python "$D/live229.py" "$WORK/fleet" --bank "$WORK/bank"
python -I -S scripts/vla_diag_rua_fleet.py "$D/pilot-plan.json" "$WORK/fleet/pilot/ledger.json"
# Check the pilot, then copy YOUR canonical digest printed after VERIFIED:
python "$D/live229.py" "$WORK/fleet" --bank "$WORK/bank" --pilot-pin "$PILOT_DIGEST"
python -I -S scripts/vla_diag_rua_fleet.py "$D/transfer-plan.json" "$WORK/fleet/transfer/ledger.json"
```

Actual times differ between runs. Do not use the published pilot digest for a new collection. Never fill missing rows from a previous run. The fixed [decision worker](../codex-136-rua-interactive-tree/worker136.py) receives only a short public question with the current gripper opening and two live RGB images. It selects `RETRY` for an opening below 0.750 after rounding to three decimals and `RETRACT` otherwise. It ignores the pixels for selection. These are controls for a trusted evaluator, not a sandbox for untrusted worker programs.
