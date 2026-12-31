# If we only change permission, can these proposals solve the task?

[Registration](../2026-12-31-codex-371-rua-forced-grant-envelope.md) · [Original 46 matched requests](../codex-369-rua-alignment-authority/README.md) · [Paired card](../codex-370-rua-paired-diagnostic-card/kitchen/report.html) · [Supplemental receipts](forced.json.gz) · [Per-request table](requests.csv) · [Report](summary.json) · [Depth breakdown](direction.json)

**For these two frozen proposals and this return rule, no decision at the initial grant point could produce a strict success on any of the 46 requests.** This is not a limit of the task: the privileged qualification controller solved both roles at every released reset. It is not a limit of RUA, of the model architecture, of other hand-back policies, or even of another motion head with the same router.

## Why 24 new controls, not 46 reruns?

Every request already had a verified Direct trajectory. For the grant alternative:

| Evidence | Requests | What we can count |
|---|---:|---|
| Actual Hybrid grant | 10 | Actual trajectory, observed hand-back |
| No grant, byte-identical proposals | 12 | Same physical commands for any cut. Reuse the outcome, **not** a synthetic return or timing. |
| No grant, different proposals | 24 | Unknown until tested. Execute only this missing branch, then replay in another process. |

The number of successes under a hindsight choice of the better branch was initially in **[0, 24]**, not zero. The host matched both learned proposals to the development heads, excluded all prior command sequences for the same start, issued the 24 unique missing branches once, and independently matched actions, states, raw contacts and poses, 280 feedback heights and judge signals in each replay. No new images, model queries, oracle actions or new benchmarks. This completed the interval at **[0, 0]**. These are deterministic identification bounds, **not** confidence intervals. The supplementary executions do not include live inference or camera costs and must not be presented as a third same-budget entry in the model ranking.

## Where did the correctly selected motions end?

The specialist selected the right starting slot 43/46 times. Under the forced-grant reading, 37/43 of those motions touched the requested object; none ended within ±20 mm of the reference’s starting depth. The hand-back comparison covers 33 matched selections with measured returns, **not** all 43. All 33 were already outside the band at hand-back and had identical signed end errors at the resolution of the logged micrometres. This locates the observed error in time, not its cause.

| Requested displacement, correct slot only | N | No target touch | Touched but short | Overshot | ≥20 ticks in band at some point | ≥20 ticks also clear and supported |
|---|---:|---:|---:|---:|---:|---:|
| Positive x | 21 | 6 | 15 | 0 | 0 | 0 |
| Negative x | 22 | 0 | 2 | 20 | 20 | 0 |
| Total | 43 | 6 | 17 | 20 | 20 | 0 |

This **exploratory** split uses the requested object’s x coordinate against the reference’s original x. It is not the symmetric two-object predicate or the full strict judge. “Clear and supported” additionally requires no robot touch of any of the three objects and all original supports. Intervals must be consecutive. A fleeting or even one-second correct depth during the push is not a released success. The longest in-band interval lasted 37 ticks (1.85 s); the longest clear and supported in-band interval was zero. In world coordinates 41/43 terminal errors were on the negative-x side. Check source-workspace calibration, signed motion tracking and the stop decision on a **separate development split** before interpreting an authority comparison as upper-model quality.

## Recount

From the repo root, Python 3.10+ standard library. The parent archive, all actually issued controls, command splices, replay receipts, derived columns and all denominators are verified. No mock outcome or new rollout is produced. Public hashes support recounting, not physical attestation without the originating host.

```sh
python -B -I -S experiments/shared/codex-371-rua-forced-grant-envelope/read371.py --verify 828057644d2313a2e4727a140560e356ca143b00114e189534358bdbe7721f7f
python -B -I -S experiments/shared/codex-371-rua-forced-grant-envelope/direction371.py
python -B -I -S experiments/shared/codex-371-rua-forced-grant-envelope/test371.py
```

`end_error_um` is signed along the requested motion: negative is short, positive is beyond. No contact takes precedence in the failure partition. `return_tick` is the zero-based first command back with the brain; `return_error_um` uses the last step under skill control. A blank return means not measured. `grant_source` is `observed`, `identical` or `new_control`. Each request remains one row.
