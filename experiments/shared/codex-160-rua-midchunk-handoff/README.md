# Who owns the last eight commands of a block?

[Registration](../2026-12-28-codex-160-rua-midchunk-handoff.md) · [Frozen roster](plan.json) · [Pilot](pilot.json) · [Remaining rows](rest.json.gz) · [Audit](card.json) · [Host utility](../../../scripts/vla_diag_rua_midchunk.py)

A policy that returns 12 actions at a time is midway through its 24th output when the first 280 ticks expire. Waiting for the chunk to finish would grant **eight extra ticks**. Ending on the last complete chunk would discard four. The protocol counts physical ticks, not calls.

| Original policy output | Ticks, one-based | Authorization |
|---|---|---|
| 1–23 | 1–276 | 23 tickets for the first writer |
| 24, first four | 277–280 | Last ticket for the first half |
| 24, last eight | 281–288 | Fresh ticket for the second half |
| 25–46 | 289–552 | 22 more tickets |
| 47, executed part only | 553–560 | Eight ticks, no padding |

In this **fixed-command control only**, the evaluator provides each writer with its designated slice of an immutable recording. At tick 280 it obtains a fresh ticket and tests the old ticket while the new one is pending. A rejected old ticket must neither advance the robot nor consume the current grant. The second writer then submits its assigned eight commands. The same split applies even when both writers are direct or both are delegated. A live agent must obtain its **own decision** after hand-back; the utility does not authorize carrying over another writer's queued actions.

## Two levels of evidence

1. **Memory only.** Route each of the 178 distinct, independently verified [TBD-VLA dual-task recordings](../codex-121-atlas-dual-transfer/README.md) through the four paths. The callback checks all seven float32 values byte for byte before acknowledging each tick. It has no simulator or policy.
2. **CPU simulation.** On the first eligible pair per workspace, replay both goal assignments through every writer path. The ticketed host actually steps the simulator. Recompute the full state stream, contact and motion events, four atomic predicate/support/contact traces and endpoint. Compare the entire physical receipt to the original. This is a subset of the same sources, not another set of tasks.

| Evidence | Source tapes | Four-path replays | Acknowledged ticks | Old tickets refused | Returned / issued skill grants | Physical receipts identical |
|---|---:|---:|---:|---:|---:|---:|
| Memory | 178 | 712 | 398,720 | 712/712 | 17,088/17,088 | Not simulated |
| CPU simulation | 8 | 32 | 17,920 | 32/32 | 768/768 | 32/32 |

**All 32 simulator replays reproduced the original motion.** There were eight each of direct → direct, direct → skill, skill → direct and skill → skill. The four workspaces each contributed one matched start in two assignment directions. For the physical replays 752 grants returned with ticks remaining; 16 closed exactly at the horizon. The 768 returns are block-level acknowledgments, **not** 768 successful skills. The two evidence layers counted 34,176 and 1,536 tickets, respectively. No replan, free extension, sensor replay or new model call was involved.

The [fixture screen](../codex-159-atlas-workspace-geometry/README.md) did not qualify any new drawer–stove triples. None were used here. The parent dual-task recordings are a separate source with its own reset and replay evidence. The original policy did not complete the joint requests; reproducing an unsuccessful motion faithfully is a valid interface check, **not** a policy success. This control says nothing about skill selection, new-writer planning quality, optimal hand-back time or speed.

## Recount and adapt

From the repository root on Python 3.10+ with NumPy:

```sh
D=experiments/shared/codex-160-rua-midchunk-handoff
python "$D/card160.py"
python -m unittest discover -s "$D"
python scripts/vla_diag_rua_midchunk.py --self-check
# Optional: your own 560 x 7 native float32 normalized OSC recording, in [-1,1].
python scripts/vla_diag_rua_midchunk.py --tape /path/to/your-actions.npy
```

The last two commands test transmission only. For a different chunk schedule call `split(query_ticks, horizon, cut, path)` with one-based query ticks, the number of confirmed ticks before hand-back and a two-letter writer path. Each returned `Slice` has a zero-based source `query`, `offset` within the original output, confirmed ticks `start`, and the permitted `count` and `writer`. This does not give the caller a ticket or permission to control a different horizon.

The public recount rechecks each receipt and original evidence identity, not the private tapes. For your own registered replication on the [original CPU stack](../codex-121-atlas-dual-transfer/README.md), use [run160.py](run160.py) with `--source` pointing to the verified original episode root. Supply `--pilot NEW_DIR`, check and bind the canonical pilot separately, then `--rest OTHER_DIR --pin PILOT_SHA256`. Use unused output directories and a distinct evidence identity. Never retry an unknown physical step. Keep raw actions and simulator state private. A 120-second guard per replay is not a speed test.
