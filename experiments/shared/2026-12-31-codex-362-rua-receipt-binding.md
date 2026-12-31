# Codex 362 · Correct host/checker joins before external RUA use

## 01 · Offline regression registration, 2026-12-31

Review of 355 against the actual 044 producer and 041 consumer found four mismatches. Host 044 emits ASCII-escaped canonical JSON and `unknown` on a missing request; 355 used unescaped JSON and only recognized `unknown_execution`. Its row repeated the suite prefix that 041 adds again when matching the roster. A checker could also be moved between two receipts without a host binding or a required replay hash.

Correct the existing 355 adapter rather than inventing another task score. Test with the 044 CPU host seam, including Chinese declarations and known/unknown action statuses. Require the 044 validator, matching per-action accounting, a checker commitment to the receipt, and independent trajectory, checker and replay commitments for scored rows. Preserve missing execution as NC and actual checker results independent of worker declarations. Reject the real *transport-only* 359 projection as a physical receipt. Test 041 manifest coverage. No new simulator, model calls, 332 reads, external services, GPU use, or score changes. Leave the original 041/044 schemas, 359 and the benchmark plan unchanged. A digest check cannot authenticate a physical judge by itself.

## 02 · Acceptance on the 044 → 355 → 041 path

[Bridge v2](codex-355-rua-full-process-bridge/README.md) now uses the host encoder and validator, exact Exam views, action order/ledger conservation and the checker-to-receipt join. It reconciles available episode and policy wait clocks and checks the final row with 041. The Chinese declaration fixture matches the roster once; a false or missing execution cannot be replaced by a worker claim. Tests reject reassigned checker evidence, inconsistent rehashed reports, continued dispatch on an unresolved action, unavailable replay for a score and the genuine 359 transport-only projection. No trajectory labels are recovered from NC.

Python 3.12.16: 15/15 bridge tests, 85/85 total across 041 (5), 044 (7), 354 (16), 355 (15), 356 (7), 358 (17), 359 (7), 360 (5), 361 (6). `python -B -I scripts/vla_diag_rua_fairness_audit.py` reproduced the published 360 audit with no new trials or model calls. 044/041 and 360 inputs unchanged. Synthetic host callbacks validate plumbing only; there is still no physical result from 359 or this adapter.
