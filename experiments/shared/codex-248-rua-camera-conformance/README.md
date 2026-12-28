# Check the image that reached each role, not just the cache hit rate

[Register](../2026-12-29-codex-248-rua-camera-conformance.md) · [Adapter check](../../../scripts/vla_diag_rua_camera_check.py) · [Standalone instructions](portable.md) · [Measured comparison](../codex-247-rua-role-camera/README.md)

**A fast cache can be wrong in two directions.** For an external camera adapter, check a new instance in both reader orders before issuing a single action. Use a pattern with different values across cameras, ticks and sessions. Verify the returned pixels against the caller's own permissions and alter the delivered copy before the next request.

```sh
python -B scripts/vla_diag_rua_camera_check.py
D=experiments/shared/codex-248-rua-camera-conformance
python -B -m unittest discover -s "$D"
python -B -I -S "$D/counter248.py" pilot
python -B -I -S "$D/counter248.py" transfer
python -B "$D/bundle248.py" --out RUA-Camera-248.zip
```

The ZIP is created only at a new path. SHA-256 `3099656e95e2ae38e5969bbaabe11b24fb5d50e40dc7188e092cf5c0429fcaf7`. Extract into a clean folder. With Python 3.10+, run `python -B -I -S verify.py` to check the published evidence or `python -B -I verify.py --synthetic` with NumPy to exercise both services. To test your own factory see [the contract](portable.md#validate-your-adapter). A four-channel depth renderer or a renderer with different site visibility for the two roles is **not** an interchangeable source.

## Counterexample using image hashes only

Both actual services [passed the matched image and motion checks](../codex-247-rua-role-camera/README.md). On one copy of the same schedule, suppose instead that the **first already-masked publication** per tick and camera was sent to both readers. This would still take 928 captures on transfer, like the correct shared service. It would take fewer transformations. Do not implement this routing on an agent.

| Outcome of a hypothetical read | [Development](pilot.json) | [Transfer](transfer.json) |
|---|---:|---:|
| Requested reads, counted once per route | 928 | 3,712 |
| Received first reader's image in place of another role's | 464 | 1,856 |
| More visible than permitted | 228 | 912 |
| Less visible than requested | 228 | 912 |
| Wrong role but equal pixels | 8 | 32 |

The last three rows partition the second row. Every route has 29 observations of two cameras with two roles and two requests each. A role-blind cache would misroute 116 requests per route. Two at the front blackout would still match; the other 114 would change pixels. Across the 16 transfer routes this is 1,824 changed deliveries. These are deliberate consequences of the masks and order, **not measured leaks**, model performance or independent task observations. The counter cannot see raw images or establish that the renderer was honest.
