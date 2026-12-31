# Codex 362 · Correct host/checker joins before external RUA use

## 01 · Offline regression registration, 2026-12-31

Review of 355 against the actual 044 producer and 041 consumer found four mismatches. Host 044 emits ASCII-escaped canonical JSON and `unknown` on a missing request; 355 used unescaped JSON and only recognized `unknown_execution`. Its row repeated the suite prefix that 041 adds again when matching the roster. A checker could also be moved between two receipts without a host binding or a required replay hash.

Correct the existing 355 adapter rather than inventing another task score. Test with the 044 CPU host seam, including Chinese declarations and known/unknown action statuses. Require the 044 validator, matching per-action accounting, a checker commitment to the receipt, and independent trajectory, checker and replay commitments for scored rows. Preserve missing execution as NC and actual checker results independent of worker declarations. Reject the real *transport-only* 359 projection as a physical receipt. Test 041 manifest coverage. No new simulator, model calls, 332 reads, external services, GPU use, or score changes. Leave the original 041/044 schemas, 359 and the benchmark plan unchanged. A digest check cannot authenticate a physical judge by itself.
