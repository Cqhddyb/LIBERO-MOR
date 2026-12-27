# Is the runtime changing the test?

Run `python scripts/vla_diag_rua_audit.py` at the repository root to verify
[receipts](replays.jsonl.gz) and rebuild the [card](card.json). The offline
check compares published hashes, schedule, counters and timings. It does not
recreate the original private action files, raw views or physics.

## Development control, not a new leaderboard

Replay **all eight** [100 development](../codex-100-rua-atlas-8b-live/README.md)
command tapes under four runtime configurations, rotating order by parent.
One layout, two objects, keep/correct instruction and normal/interrupted release.
The original policy used fixed pose tools. We intercept the resulting 7D OSC
requests **after** the original controller, not a conversion from arbitrary
poses. No new decisions or claims are made. Each tape preserves the requested
and applied commands separately, including the interrupted gripper command.

| Executor | Reads | Episodes | Hand-backs | RGB-D captures / requests | Render calls | Read wait (s) | Loop (s) |
|---|---|---:|---:|---:|---:|---:|---:|
| Direct | Repeated | 8 | N/A | 192/192 | 384 | 12.81 | 26.76 |
| Direct | Cached | 8 | N/A | 64/192 | 128 | 6.02 | 19.92 |
| Hybrid | Repeated | 8 | 24/24 | 192/192 | 384 | 12.99 | 27.01 |
| Hybrid | Cached | 8 | 24/24 | 64/192 | 128 | 6.12 | 20.03 |

All 32 replays match the parent command, state-stream, process and terminal
hashes (8,960 executed ticks). Strict labels and declarations belong to the
**eight** parent rows only: two strict successes, both reported FAILED. No DONE
was emitted; false DONE / DONE is undefined. Hand-back means the command grant
ended, **not** that a learned skill succeeded. These positive-path grants do
not exercise the exception cases covered separately by synthetic tests.

At ticks 0, 140, 240 and 280, three simulated readers each request both views.
The front view at tick 140 must be black for all readers. We compare hashes
before and after publishing, mutate each delivered copy and check the clock.
The two sensor render calls are RGB and depth; only RGB is served. Pairing by
parent and executor gives 16 comparisons, not 16 independent tasks. Caching
reduced read wait and loop wall time on all 16, with median paired reductions
of 52.9% and 25.4%. Times include the final observation but not setup, teardown
or inference. This software-rendered repeated-read workload is **not** evidence
of improved policy success, fewer live timeouts or deployed throughput.

## Host integration

[`Hybrid`](../../../scripts/vla_diag_rua_hybrid.py) is a trusted single-episode
host component, not a sandbox or a replacement for the historical pose API.
Keep actual callbacks, authority tokens, timing and all raw observations inside
the evaluator. Pass only approved data through an external worker boundary.
The consumer cannot choose its own permissions or intervention version.

```python
from scripts.vla_diag_rua_hybrid import Frames, Hybrid, self_test

# First check the trusted host in isolation; no model weights needed.
self_test(Hybrid)

# With evaluator-owned sensor and step callbacks:
frames = Frames(capture, publish, version=mask_revision,
                permissions={'public': ('agentview', 'robot0_eye_in_hand')})
host = Hybrid(instruction, initial_obs, step, budget=280, frames=frames)
image = host.read('agentview', frame=0, profile='public')
host.submit(direct_block, frame=0)  # 1..20 rows of 7 normalized float values
with host.delegate(20, frame=host.tick) as token:
    host.submit(skill_block_of_20, frame=host.tick, lease=token)
assert host.owner == 'direct'
```

The host should check every returned receipt against its input tick. Do not
rebase stale requests on a fresh tick. Early return uses `release(token, reason)`;
normal expiry is automatic. Cancellation and timeout act at block boundaries,
not mid-callback. A backend exception closes the session as unknown. Never
retry the outstanding command or infer that a partial execution was a failure
of the policy. Use a new session and frame source for each episode or change
of permissions/intervention. Camera transformations must be deterministic for
a given frame; never forward a raw fallback.

To reproduce the actual physics check on a compatible CPU software EGL host
with the original private `requested.npy` files under `<source>/<parent-key>/`,
run `parity112.py <source> <new-root> --stop 4` then, only after verifying the
pilot, `parity112.py <source> <same-root> --stop 32`. Use a new experiment ID
and separate output for any new measurements. See the [protocol and limits](../2026-12-27-codex-112-rua-hybrid-parity.md).
