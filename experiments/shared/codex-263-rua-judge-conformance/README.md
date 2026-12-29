# Can your Hybrid evaluator reject a self-confirming success?

[Registration](../2026-12-29-codex-263-rua-judge-conformance.md) · [Reusable checker](../../../scripts/vla_diag_rua_endpoint_check.py) · [Portable guide / 中文接入](portable.md) · [Evidence](card.json) · [Original goal audit](../codex-225-rua-judge-target/README.md)

**A judge that ignored all monitored finger contacts agreed on every archived transfer record. It failed three purpose-built tests.** Historical agreement alone is not an adequate integration check. This kit tests the evaluator, not the model. The physical function takes only the current user goal, horizon, tick count and measured endpoint statistics. It never receives the initial request, chosen skill or agent declaration.

## Test a host before collecting scores

From the repository root, with Python 3.10+ standard library and a new output path:

```sh
python -B -I -S experiments/shared/codex-263-rua-judge-conformance/bundle263.py RUA-Judge-263.zip
# Verify SHA-256 before unpacking. Then, inside a fresh extraction directory:
python -B -I -S example_judge.py fixtures.json example.json
python -B -I -S check_endpoint.py fixtures.json --pin be9445c3aebeadc72caf4f0010a1e880768455ca623590f55d6c16d3743bd743 --check example.json
```

ZIP: 8 files, 107,104 bytes, SHA-256 `57eb437191503110f5d7fdfc941bb04903f696070e94ff36332b11b78f1b99b2` on Python 3.10 and 3.14. Replace `verdict(row)` in a copy of [the example adapter](example_judge.py) and check all five published inputs using the [separate digests](portable.md). The fixtures contain no verdict, policy checkpoint or simulator. They are public engineering controls, not a secret test. Do not send them to a policy.

## Which broken judges would have passed a historical replay check?

Counts are disagreements with the original independent decision for the indicated field, not additional robot failures or new trials. The right column uses [synthetic controls](controls263.py), **never** added to the live denominators. A rule that needs a selected skill or a declaration is evaluated only where available.

| Incorrect decision rule | [Living transfer](../codex-131-rua-living-hybrid/README.md) | [Kitchen/study transfer](../codex-176-rua-tray-hybrid/README.md) | Synthetic tests |
|---|---:|---:|---:|
| Treat `DONE` as strict success and `FAILED` as failure | 12/32 | 35/64 | 21/36 |
| Require the original rather than updated goal | 9/32 | 27/64 | 23/37 |
| Judge the selected skill's goal instead | 7/32 | 4/64 | 20/36 |
| Check the predicate only on the last tick | 0/32 | 0/64 | 9/37 |
| Substitute direct support for strict success | 0/32 | 0/64 | 13/37 |
| Ignore terminal finger contacts | 0/32 | 0/64 | 3/37 |
| Return the strict bit for the low-impact tolerant criterion | 0/32 | 0/64 | 5/37 |
| Sum per-body robot contact ticks rather than taking their union | 0/32 | 0/64 | 1/37 |
| Turn a truncated execution into a confirmed physical failure | NA | NA | 2/2 |

The living-room declaration shortcut adds one false success and loses 11 genuine successes. In the other panel it loses 35 genuine successes. Using the selected goal creates seven and four false positives respectively, while retaining the obsolete goal only loses successes here. Do not add these errors: they refer to the same episodes.

The same 8B controller ran the archived trajectories in lockstep. Strict, low-impact tolerant and supported decisions recomputed from evaluator measurements all match their original labels. Each yields 15/32 and 45/64 positives on transfer, 6/8 and 14/16 on development. This is not a proof of equivalent definitions. For example, an object can meet the predicate while the robot is touching the receiver, or a bystander may have moved before a clean release. The challenge tests precisely those distinctions. It does not reconstruct proprietary traces or measure visual inference, real-time performance, or a Direct-versus-Hybrid gain.

## Rebuild

```sh
D=experiments/shared/codex-263-rua-judge-conformance
python -B -I -S "$D/card263.py" --development
python -B -I -S "$D/card263.py" --out judge-inputs
python -B -I -S "$D/test_judge263.py"
# In addition, re-run the upstream archived receipt checks (NumPy and Pillow).
python -B -I "$D/card263.py" --parents
python -B scripts/vla_diag_rua_audit.py --fairness
```

The public command and state commitments are checked against the archived receipts. Originating hosts still need independent instrumentation and physical replay. The endpoint table cannot establish how a trajectory reached a state or whether it maintained an early success. For interrupted live episodes use [scheduled accounting](../codex-256-rua-scheduled-outcomes/README.md). For matched final targets and declaration errors in your own already verified episodes use [225](../codex-225-rua-judge-target/README.md#check-your-own-completed-episodes).
