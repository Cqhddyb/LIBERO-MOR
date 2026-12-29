# A hand-back is a timestamp, not a permanent success

[Registration](../2026-12-29-codex-271-rua-subgoal-cache.md) · [External checker](../../../scripts/vla_diag_rua_subgoal_cache.py) · [Offline guide / 中文接入](portable.md) · [First two panels](first.json) · [Shared destinations](shared.json)

**Recheck both subgoals against the same final ten ticks.** For example, of 22 existing ordered MolmoAct2 executions, the first placement passed at hand-back in all 22, but only four remained locally valid on every remaining tick. Eight lost at least one condition and recovered by the end. Ten did not recover by the terminal window. The original 12 retained endpoints are therefore **4 + 8**, not 12 uninterrupted placements. This is not evidence that 18 objects fell: in six cases the first invalid tick was missing only release.

| Existing execution panel | First complete at 280 | Uninterrupted | Recovered | Lost at end | First completed late | Both at end |
|---|---:|---:|---:|---:|---:|---:|
| [Learned skill](../codex-194-rua-ordered-learned-skills/README.md), sentence order | 11/11 | 3 | 3 | 5 | 0 | 0 |
| Same requests, reverse order | 11/11 | 1 | 5 | 5 | 0 | 0 |
| [Split-bin controls](../codex-267-atlas-tabletop-witness/README.md), A then B | 342/350 | 342 | 0 | 0 | 2 | 339 |
| [Shared tray](../codex-270-atlas-destination-square/README.md), A then B | 172/175 | 165 | 7 | 0 | 0 | 171 |
| Shared basket, A then B | 175/175 | 161 | 14 | 0 | 0 | 163 |

The learned panel comprises 11 requests at eight starts selected for demonstrated component skills. Its order and hand-back were supplied by the host. The split and shared controls use a privileged geometric controller on the same 175 starts; tick 280 marks a segment boundary, not a live callback. Never pool panels, compare them as agents, or count these records as new physical trials. Endpoint results were already known. This is an audit of alternative judges on existing traces.

## Which shortcuts give the wrong verdict?

A local condition requires the native predicate, direct contact with the requested destination and no finger contact on the target. Ten consecutive local ticks give a completion certificate. The reference requires both local certificates in the **same terminal window**. It is neither the native strict score nor a direct measurement of supporting force. Strict checks finger contact on *all* monitored bodies and does not require direct contact between the object and destination.

| Panel | Shortcut | Accepted | False accepts | Missed completions |
|---|---|---:|---:|---:|
| Learned, both orders | Freeze first at tick 280 | 1 | 1 | 0 |
| Learned, both orders | Latch any qualifying window in each respective segment | 1 | 1 | 0 |
| Learned, both orders | Refresh first only if its fingers register contact | 0 | 0 | 0 |
| Split-bin controls | Each of the three rules separately | 337 | 0 | 2 |
| Shared-bin controls | Freeze first, or refresh only on touch (each) | 334 | 0 | 0 |
| Shared-bin controls | Latch any qualifying window in the two respective segments | 336 | 2 | 0 |

Refreshing only on touch had **no positive calls** on the learned panel, so its false share is undefined. It also missed two first-target invalidations without a finger touch in that whole segment, one of which persisted at the endpoint. This does not rule out other contacts. The split-bin controls show the opposite error: the first target can become locally complete *after* hand-back. Cache camera frames within a valid observation boundary, not a stale conclusion about the world.

### Two counterexamples to permanent completion flags

Of the 347 shared-bin controls with a valid first placement at tick 280, 21 briefly lost that status and recovered. Twenty first lost direct contact with the destination; one first failed release. Twenty of the 21 had **no first-object finger contact** in the second segment. A touch-triggered refresh can miss these transient changes even though its endpoint counts agree here. This is a post hoc trace audit, not an estimate of a planner's mistake rate.

Both false accepts from latching came from the shared basket. In both, the first placement passed at the end but the second had only passed earlier. The [full population](../codex-270-atlas-destination-square/README.md) matters: restricting the audit to fully witnessed starts would discard these examples.

| Zero-based control index | Second object's final ten ticks | Why the cached answer differs | Native strict |
|---|---|---|---|
| 85 | `2222222222` | Direct contact without the required containment predicate | No |
| 169 | `3313333333` | Containment but no direct contact at tick 553 | Yes |

Here `1` means the predicate alone, `2` direct contact alone and `3` both, with no finger contact. Neither failure implies an unsafe drop. In particular, the second case is **not** a native strict scoring error. Publish the exact criterion instead of retrospectively changing which score defines success.

## Reproduce

```sh
D=experiments/shared/codex-271-rua-subgoal-cache
python -B -I -S "$D/independent271.py"
python -B -I -S "$D/shared271.py"
python -B -I -S -m unittest discover -s "$D"
python -B -I "$D/card271.py"
python -B -I "$D/bundle271.py" RUA-Subgoal-Cache-271.zip
```

The first three commands need only Python 3.10+ standard library. The other two also verify the [original skill transfer](../codex-195-rua-retention-interface/README.md) and need the repository dependencies. The six-file offline archive is 57,702 bytes, SHA-256 `1ce24efbc2651c344fa75f68dee246773950925f4435125419ce44abce79d25e`. It includes the learned panel, its expected result and two standalone checkers. Use the [guide](portable.md) to evaluate traces from your own trusted host. This does not recreate the physics or verify the source of events on another machine.
