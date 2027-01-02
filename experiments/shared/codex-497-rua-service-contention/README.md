# Does one busy controller stall its neighbors?

This is a **host test**, not a robot or model score. Three processes control three artificial MuJoCo sliders on independent 20 Hz clocks. A slot is permission to enter an upper-worker service, **not** a GPU. Each lane has its own upper and skill IPC worker. The test changes the number of admission slots, not the action representation or a policy. See the [registration](../2027-01-02-codex-497-rua-service-contention.md) and the [base three-clock fixture](../codex-435-rua-parallel-clock/README.md).

**Already have your own controller logs?** [Audit your queue and receiver traces](portable.md) with the same CLI used for Direct and Hybrid policies. No simulator or task assets are needed.

## What does the test charge?

The clocks keep advancing during observation, queueing and calls. Every miss holds position with the previous gripper command, costs one tick and cannot extend the episode. The baseline fixture delays one camera, one upper callback and one skill callback at startup. The **new** challenge is on each lane's fifth upper invocation. The first lane acquires before a three-way barrier, then holds the slot for at least 180 ms before IPC. The other two request a slot only after the barrier. In the first run each has its own slot; in the second all share one. The barrier itself is never counted as waiting for a slot.

`upper_holds` partitions only deadlines already attributed to the upper callback by the receiver. It reports synchronization, waiting while all slots were demonstrably occupied (`queue_busy`), other queue time (`queue_unconfirmed`), deliberately inserted delay, the worker call including IPC, and residual time. `burst` restricts this to the fifth invocation. Timestamps are monotonic, relative to one parent epoch per run, and intervals exclude the right endpoint. A gap between observations of lock acquisition and release is not proof of contention. The raw preflight cannot authenticate a foreign machine or measure computation inside a model.

## Run your own synthetic preflight

Only `--new` runs the simulation. Use the same Windows CPU profile as the base test: Python 3.10.22, NumPy, MuJoCo 3.4.0, GLFW and more than 8 GiB free memory. No model, CUDA or cluster resources are required. Choose a **new directory** under an existing private parent, with no competing benchmark run. Record the plan digest first. If the stop file is present, do not begin. Keep the directory even after an error. Missing or late physical acknowledgments invalidate the comparison; do not issue the missing portion again.

```sh
python -B -I -S scripts/vla_diag_rua_service_queue.py --plan
python -B -I scripts/vla_diag_rua_service_queue.py --new PRIVATE/one-pair --pin PLAN --stop PRIVATE/STOP --text
python -B -I -S scripts/vla_diag_rua_service_queue.py --verify PRIVATE/one-pair/complete.json SEAL --text
```

`SEAL` is the printed canonical digest. Omit `--text` for detailed JSON including per-lane hold ticks and verified overlap. Each process must contribute at least 250 complete physical acknowledgments within a shared interval of at least 13 seconds. Every screen, packet and applied command is checked against receiver records, followed by serial re-simulation and re-rendering. The initial observation packets must match across capacities. Later observations can differ because missed control ticks alter the trajectory. The verifier checks the recorded commitments, not the original private bytes. The two runs are in fixed order, not a causal estimate of throughput or prolonged stability.

## What happened in the two admitted runs?

**Both lanes waiting behind the first worker missed three acceptance points at the controlled call.** In the three-slot run neither waited through a single occupied deadline. In the shared run both were still queued at physical deadlines 87, 88 and 89 (one-based). At all six lane-deadlines the only slot was occupied by lane 0's fifth invocation. The other three busy-slot holds in the full run occurred at startup, not at the controlled call.

| Slots | Queue on fifth call, lanes 1 / 2 (ms) | All holds / 840 | Of which inside upper | Barrier / busy queue / injected / worker | Confirmed overlap (s) |
|---:|---:|---:|---:|---:|---:|
| 3 | 0.0041 / 0.0024 | 15 | 6 | 0 / 0 / 6 / 0 | 13.9480842 |
| 1 | 184.7154 / 183.5781 | 27 | 19 | 4 / 9 / 6 / 0 | 13.9498950 |

The 19 upper holds are **not** 19 deadlines spent running the worker. No deadline fell in the worker-call interval; each lane still made 14 upper calls. In each run 84 images and 843 states including resets matched independent replay, and 30 grants returned. After return the next writer was direct / delegated / hold on 12 / 17 / 1 ticks with three slots and 12 / 15 / 3 with one slot. A grant can return correctly and still leave no command ready for the next tick. Keep the original physical budget; separately report host contention rather than deleting the held ticks or ascribing them to policy compute.

From the repository root, standard library only:

```sh
python -B -I -S scripts/vla_diag_rua_service_queue.py --verify experiments/shared/codex-497-rua-service-contention/receipt.json 09f26a036bd0ddd0d64007b76aa3cfa71e639e8b13035b695fbfb27d5ff940a6 --text
python -B -I -S experiments/shared/codex-497-rua-service-contention/recount497.py
python -B -I -S -m unittest discover -s experiments/shared/codex-497-rua-service-contention
```

The [alternate counter](recount497.py) starts from every receiver deadline with no active command and finds the occupant of each peer's slot on the same epoch. It does not estimate missed ticks from the milliseconds above.
