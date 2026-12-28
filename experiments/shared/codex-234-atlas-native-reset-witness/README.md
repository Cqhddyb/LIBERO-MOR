# Can a controller solve the task at the exact start seen by the policies?

[Registration](../2026-12-29-codex-234-atlas-native-reset-witness.md) · [New controls](plan.json) · [Pilot](pilot.json) · [Counts](card.json) · [Prior coverage audit](../codex-233-atlas-native-joint-coverage/README.md)

**Yes for both assignments at all 165 tested starts.** The two native policies had identical initial state and image commitments, but the historical controller had different reset and handover hashes. We kept those old records and ran the same privileged geometry controller at the **native** starts. We did not run either policy again. Selection used the input mismatch, not model performance.

| Workspace | Starts with both assignments witnessed / starts | Witnessed requests | Held another 20 ticks / observable |
|---|---:|---:|---:|
| Main | 42/42 | 84/84 | 84/84 |
| Kitchen | 45/45 | 90/90 | 90/90 |
| Living | 43/43 | 86/86 | 83/83 |
| Study | 35/35 | 70/70 | 70/70 |
| **Total** | **165/165** | **330/330** | **327/327** |

The 330 requests have 180 distinct goal conjunctions. Two reversed assignments at one start are paired, not independent. Every new run matched the registered 30-tick reset trace and handover state. A separate process replayed the full 560 actions at 20 Hz in lockstep. There were 184,800 control ticks and the same number of replay ticks. The privileged controller runs A then B for 280 ticks each. A policy is not required to use this order.

* Both objects had consecutive bilateral contact, lift and carry. Both required predicates and direct supports held over the final ten ticks, with no monitored finger contact and no reversed-placement predicate in that window. All 330 were strict and tolerant. No three-tick collateral finger-contact streak was observed. This is not proof of zero incidental contact.
* `strict20` checks twenty additional ticks after the first ten-tick strict streak. Three living-room trials ended too soon to check; they are neither failures nor passes for this metric. No observed follow-up failed and none that passed ended non-strict.
* Together with the **80 already matched** lower-workspace requests, physical evidence now exists for **410/410** completed native comparisons. This does not repair the old witness hashes, fill the other 270 catalog entries with policy scores, or prove visual solvability. The [previous snapshot](../codex-233-atlas-native-joint-coverage/full.json) still correctly withholds its original exact-witness score. No new policy score is defined here.

## Verify without a simulator

From the repository root, Python 3.10+. The first command uses only the standard library. It joins both policies to the plan, checks the five non-overlapping receipt sets and recounts the motion events and terminal proof. The next two commands also require NumPy and Pillow. They rebuild the control plan and compare the original and independent verdicts, including any unconfirmed request IDs by slot. Public receipts commit to the private actions and state histories; these commands do not re-simulate or prove the provenance of those bytes.

```sh
D=experiments/shared/codex-234-atlas-native-reset-witness
python -B -I -S "$D/independent234.py"
python -B "$D/card234.py"
python -B -m unittest discover -s "$D"
```

The canonical card digest is `f7ed0ec0fd5be87855bb1bb32581738e2ef631096896f86d74ac59837c7a2f2f`. Join by `ticket.slot` into `plan.json` and then by `request`, not by shard order. The pilot contains four noncontiguous pairs. Never give the controller plan, replay evidence or evaluator state to a policy.
