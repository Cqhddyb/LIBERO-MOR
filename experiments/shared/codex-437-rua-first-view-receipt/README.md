# Identify a rejected first view without recapturing / 首包拒绝分项收据

[Registration](../2027-01-01-codex-437-rua-first-view-receipt.md) · [Wrapper](../../../scripts/vla_diag_rua_first_view_receipt.py) · [Fixture evidence](sample.json)

**One read, no fallback.** The [previous refusal](../codex-436-rua-clocked-contact/README.md) did not record the rejected screen. Its cause remains unknown. The wrapper is for **new, separately registered hosts**; it does not change frozen jobs or retroactively attribute any earlier refusal.

| Field | Meaning |
|---|---|
| `admitted` | Original reader returned both views, the complete screen commitment matched and both returned image byte streams matched the committed RGB. Not an action or success signal. |
| `different` | Comparable fields with different commitments: `handover`, `front`, `wrist`, `segmentation` or `visibility`. The last two concern the front segmentation and three per-owner pixel counts. |
| `missing` / `invalid` | No field produced, or malformed field. Neither is evidence of an actual channel change. |
| `payload_error` | Returned images did not match the observed digests or failed shape/type checks. Not tested when the underlying reader throws. |
| `stage` | Failure on freeze, failure while reading, or return from the underlying reader. A return can still be refused. |

Static artificial slider only. With unchanged reference the upper callback delegated to the skill callback using the same packet. Changing one of five reference fields or both front and segmentation caused **6/6** refusals before either callback, with the exact affected fields. Each case froze once and read one pair; the reference calibration is separate. The fixture injected reference differences, not a real hardware fault. Ten offline checks also cover partial observations, switched payloads, altered records and repeat attempts. No policy, control ticks or task scores.

```sh
python -B -I -S experiments/shared/codex-437-rua-first-view-receipt/fixture437.py --verify experiments/shared/codex-437-rua-first-view-receipt/sample.json 7063bd77d93a1f3a0f768211c5e53005118cc466a4b9e96b15f3113a7c91f539
python -B -I -S experiments/shared/codex-437-rua-first-view-receipt/test437.py
```

## Host integration (opt-in, not the frozen 436 command)

Bind the wrapper and underlying renderer source hashes in the new plan. Supply the **original** job key and expected full-screen SHA-256 from the organizer, never the incoming values. The public receipt commits to the original start but omits its geometry. Store a copy after stopping the clock, including on failure. Do not swallow exceptions, pass the receipt to the policy, retry a frame or replace the expected screen.

```python
from vla_diag_rua_first_view_receipt import WitnessedViews, canonical, digest

views = WitnessedViews(strict_views, job['key'], job['screen'])
try:
    # Call the normal host once. It uses views.freeze(data, frame), then views.read(frame).
    result = run_once(views)
finally:
    receipt = views.receipt
    if receipt is not None:
        with receipt_path.open('xb') as out:
            out.write((canonical(receipt)+'\n').encode('ascii'))
        retain_seal_separately(digest(receipt))
```

`run_once` and `retain_seal_separately` denote host-owned callbacks. A process that exits before the receipt exists is unknown, never cleared for a retry. The extra hashes cost time on the original clock; do not subtract that overhead. For an independently held seal and a canonical JSON receipt:

```sh
python -B -I -S scripts/vla_diag_rua_first_view_receipt.py receipt.json --trial KEY --screen EXPECTED_SCREEN --seal RECEIPT_SHA256
```

A valid receipt can describe **rejection**. Check `admitted`, not just the process exit status. Hash comparisons localize disagreement, not its cause, and do not authenticate untrusted hosts.
