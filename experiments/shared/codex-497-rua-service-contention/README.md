# Does one busy controller stall its neighbors?

This is a **host test**, not a robot or model score. Three processes control three artificial MuJoCo sliders on independent 20 Hz clocks. A slot is permission to enter an upper-worker service, **not** a GPU. Each lane has its own upper and skill IPC worker. The test changes the number of admission slots, not the action representation or a policy. See the [registration](../2027-01-02-codex-497-rua-service-contention.md) and the [base three-clock fixture](../codex-435-rua-parallel-clock/README.md).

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
