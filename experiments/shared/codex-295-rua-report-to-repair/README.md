# Did the supervisor report the errors the skill could fix?

[Registration](../2026-12-30-codex-295-rua-report-to-repair.md) · [Full card](card.json) · [Reproduce / 中文](portable.md) · [Supervisor decisions](../codex-291-rua-delegation-chain/README.md) · [Four physical interventions](../codex-293-rua-split-repair/README.md)

**The 8B supervisor reported 22 confirmed misdeliveries. Only two were among the 60 its host could have corrected.** This is the registered forward menu with fresh hand-back frames on the original first choices. The supervisor could report an error, not order a retry. We matched its recorded answers to a **fixed host rule** on separately measured, equal-time branches. These are not autonomous or live success rates.

## Same count, different mistakes

Of 292 instructions, 287 had an observed split decision. Five had no dispatch. Among the 287, 209 had a confirmed misdelivery; 22 were reported, 186 allowed to continue and one had an invalid reply. The supervisor also signalled a wrong bin on one unresolved placement, not counted as a confirmed report. No ready placement in this selected set was misreported as wrong.

| First object actually in | Confirmed wrong | Reported wrong | Repair only | Reported **and** repair only | Repair opportunity missed |
|---|---:|---:|---:|---:|---:|
| Basket | 145 | 22 | 22 | 2 | 20 |
| Tray | 64 | 0 | 38 | 0 | 38 |
| Total | 209 | 22 | 60 | 2 | 58 |

The two sets of 22 basket cases were **not the same**: 20 reports had no successful recovery under this rule, and 20 recoverable cases went unreported. The supervisor did not flag any of the 38 recoverable tray cases. The result is specific to these checkpoints, menus, observations and controller. It does not establish a training or architectural cause. “Repair only” means the measured joint intervention passed and the matched continuation did not; another controller might succeed elsewhere.

## What the host would deliver

* **Selected** takes the original tool choice for each instruction. Counts retain all 292 requests. `Seen` counts split choices with a measured first placement, not an extra denominator for completion. An absent dispatch has no endpoint, not a recorded physical failure.
* **Forced** checks both first placements per instruction: 584 references, including 291 confirmed wrong, 291 ready and two unresolved. The same physical branch can serve opposite intentions; these are not independent episodes. On fresh 8B forward, two wrong placements would be rescued and one correct continuation lost. Both placements would pass for just **2/292** instructions.
* **Capture** is reported repair-only opportunities / available repair-only opportunities among confirmed misdeliveries. **Counts** are always keep → stop on reports without repair → fixed host. Gains and losses are paired against always keep. Only an explicit `misplaced` report triggers the host to retry A and redirect B. `continue` keeps the original plan after waiting. Other answers earn no completion credit. They are not simulated crashes or successful stops.

| Checkpoint / menu | Image | Seen | Selected capture | Counts / 292 | + / − | Forced capture | Counts / 584 | + / − |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| 2B forward | Hand-back | 282 | 0/29 | 113 → 113 → 113 | +0 / −0 | 0/113 | 280 → 280 → 280 | +0 / −0 |
| 2B forward | Before release | 282 | 0/29 | 113 → 113 → 113 | +0 / −0 | 0/113 | 280 → 280 → 280 | +0 / −0 |
| 2B forward | Reset | 282 | 0/29 | 113 → 113 → 113 | +0 / −0 | 0/113 | 280 → 280 → 280 | +0 / −0 |
| 2B reversed | Hand-back | 292 | 0/113 | 1 → 0 → 0 | +0 / −1 | 0/113 | 280 → 0 → 0 | +0 / −280 |
| 2B reversed | Before release | 292 | 0/113 | 1 → 0 → 0 | +0 / −1 | 0/113 | 280 → 0 → 0 | +0 / −280 |
| 2B reversed | Reset | 292 | 0/113 | 1 → 0 → 0 | +0 / −1 | 0/113 | 280 → 0 → 0 | +0 / −280 |
| 8B forward | Hand-back | 287 | 2/60 | 71 → 71 → 73 | +2 / −0 | 2/113 | 280 → 279 → 281 | +2 / −1 |
| 8B forward | Before release | 287 | 5/60 | 71 → 71 → 76 | +5 / −0 | 5/113 | 280 → 277 → 282 | +5 / −3 |
| 8B forward | Reset | 287 | 1/60 | 71 → 71 → 72 | +1 / −0 | 1/113 | 280 → 262 → 263 | +1 / −18 |
| 8B reversed | Hand-back | 291 | 0/109 | 16 → 0 → 0 | +0 / −16 | 0/113 | 280 → 2 → 2 | +0 / −278 |
| 8B reversed | Before release | 291 | 0/109 | 16 → 0 → 0 | +0 / −16 | 0/113 | 280 → 1 → 1 | +0 / −279 |
| 8B reversed | Reset | 291 | 0/109 | 16 → 0 → 0 | +0 / −16 | 0/113 | 280 → 0 → 0 | +0 / −280 |

All rows above are transfer results. Strict and witnessed outcomes agree here, **not** on every development branch. Every measured branch uses 840 consecutive 20 Hz control ticks. Do not import the old 560-tick baseline: even a wait can affect the outcome. The reversed menu often produces review requests; loss of credit for abstaining is not an incorrect physical repair. See `lost_to_reversal` and `lost_to_abstain_or_invalid` separately in the card.

## Reproduce from the repository

```sh
D=experiments/shared/codex-295-rua-report-to-repair
python -B -I -S "$D/audit295.py" verify
python -B -I -S "$D/bundle295.py" RUA-Report-to-Repair-295.zip
```

The [portable archive](archive.json) includes the decision and intervention evidence, a development-only receiver-motion audit and an external worker smoke test. Verify after extraction with `python -B -I -S host.py verify`. New feedback logs on the **same** registered panel can be graded on forced outcomes only. A new physical environment needs its own matched interventions, not this lookup table. Verification uses Python 3.10+ and the standard library. It checks stored scores and physical event records, not raw simulator tapes, camera bytes or weights.
