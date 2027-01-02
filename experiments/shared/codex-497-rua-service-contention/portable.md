# Which receiver deadlines coincided with a full service queue?

`queue-audit` is an **offline check of your host**. It does not run a model, change your budget, or turn queue time into estimated failures. A buffered command can still arrive while the upper process waits. It is counted as **written**, not held.

## Export a working pair of files

From the repository root, Python 3.10+ with the standard library:

```sh
python -B -I -S scripts/vla_diag_rua.py queue-audit --example 1 --export one-slot --text
python -B -I -S scripts/vla_diag_rua.py queue-audit --example 3 --text
```

For the first example, use the printed `plan` and `ledger` digests as `PIN` and `SEAL`. Use the same command for your own files. The optional output and export directory must be new.

```sh
python -B -I -S scripts/vla_diag_rua.py queue-audit --plan one-slot/plan.json --pin PIN --ledger one-slot/ledger.json --seal SEAL --out result.json --text
```

The two examples [project recorded receiver clocks](portable497.py) from the [synthetic host experiment](README.md), not live participant data. In the shared-slot run 27 out of 840 ticks were holds. Nine of those were queued at a fully occupied service; ten were inside the upper callback but outside both queue and worker; eight were outside the upper callback. The other 813 were commands. The three-slot run had 15 holds, none at a full queue. These counts do **not** establish that increasing capacity would recover every held tick.

## Record your own run

1. **Freeze the admission plan before starting.** Use one common monotonic epoch in integer nanoseconds and one finite pool. Record `service` as a SHA-256 commitment to the participant, version, worker endpoints and pool configuration. Use a local label for the clock, not a hostname. Use a fresh host-owned session ID for each reset, including reused lanes. IDs and clock names are 1–96 ASCII letters, digits, dots, underscores or hyphens, starting with a letter or digit. Every session declares its `ticks` and `step_ns`. Save the SHA-256 of the exact UTF-8 file bytes independently.

    ```json
    {"schema":"rua-shared-service-v1","clock":"hostA-run1","service":"<64 lowercase hex>","slots":1,"sessions":[{"id":"episode1","ticks":2,"step_ns":50000000}]}
    ```

2. **Log at the receiver and at service admission**, not from model self-report. Save the following ledger after the run. `first_ns` is the first **acceptance deadline**, not the episode origin. `ticks` contains one `W` for each confirmed command and one `H` for each confirmed fallback hold. Use the writer receipt, not equality to the previous action. Unknown, missing, late physical acknowledgment or an interrupted trace means no complete audit. Never pad a timeout with holds. Count `requests` independently of the call log. Keep every upper call in order, including calls that finish after the last deadline.

    ```json
    {"plan":"<exact plan file SHA-256>","sessions":[{"id":"episode1","clock":"hostA-run1","first_ns":50000000,"ticks":"HW","requests":1,"calls":[{"index":0,"slot":0,"start":1000000,"queued":2000000,"acquired":3000000,"invoke":4000000,"reply":61000000,"released":62000000,"end":63000000}]}]}
    ```

    `index` and `slot` start at zero. Each call records entry to the upper callback, queue entry, admission, start and end of worker round trip, service release and exit from the callback. Use the **same epoch** for all sessions, not per-session elapsed times. Record IPC and synchronization honestly. This version supports at most one in-flight upper call per session; slot occupations cannot overlap on the same slot. An absent peer, incomparable clocks, multiple pools or other hidden tenants make attribution incomplete. Do not use the result to certify fairness in those cases.

3. **Seal the exact ledger bytes separately.** The checker computes each deadline from the frozen step and intersects it with half-open intervals `[start,end)`. `queue_busy` means waiting before admission while every slot was occupied by other logged sessions. `queue_unconfirmed` means waiting without that evidence, *not* proof the service was idle. `worker` includes transport. `upper_other` includes time in other parts of the callback, and `outside` includes everything else. The full JSON separates `held` and `written` by session. `busy_deadlines` lists `[one-based tick, zero-based call, W or H]`. These are coincidences on the recorded timeline, not a causal decomposition or a model leaderboard. The tool cannot verify a host's honesty or recover unlogged work.
