# When should an agent take control back?

[Protocol and dated results](../2027-01-01-codex-460-rua-recovery-dose.md) · [fixed design](plan.json)

**One command from a fresh checkout** (Python 3.10+, standard library only):

```sh
python -B -I -S scripts/vla_diag_rua.py example recovery --text
```

The [entry](recovery460.py) uses the 402 compiler in this repository, checks both original releases, the same observation and command prefixes and all measured branches. It neither contacts an endpoint nor loads a simulator. Add `--out recovery.json` to save a new native report. Canonical JSON SHA-256: `3ab3e918a72552487a0baf406544f6a03783964f4f4b4821bec0aa3bc68c0bb9` (not the hash of the file with a terminal newline).

For an independent recount, first save the native report as above, then run the commands below. Skip the build step if you already have the verified ZIP. [recount460.py](recount460.py) uses no project imports: it reads the registered requests and the recorded 280-tick signals, recomputes the final 20-sample window in physical object order, contact-signed progress, release, safety and nominal checks, then compares choices, actual actions and clocks with the native export. This second implementation is a check on the archived signals, not a new raw-state replay or independent certification of the party that recorded them.

```sh
python -B -I -S experiments/shared/codex-402-atlas-instruction-pairs/bundle402.py --build pairs.zip
python -B -I -S experiments/shared/codex-460-rua-recovery-dose/dose460.py pairs.zip both
python -B -I -S experiments/shared/codex-460-rua-recovery-dose/live460.py pairs.zip both
python -B -I -S experiments/shared/codex-460-rua-recovery-dose/recount460.py pairs.zip recovery.json
```

The unit is an **instruction**, paired across conditions and controls. Two opposite instructions share each of eight starting states. These are known development cases, not independent tasks. Each run has 280 ticks, 20 Hz simulated time, a single 120 s wall budget and no simulated progress during policy waits. In the half-gain condition, the actuator scales XYZ commands by 0.5 for ticks 121–160 *after* selecting the writer. Rotations and gripper commands are not attenuated. The controllers use the same fitted visual/trajectory skill. A fixed offset shifts a suffix, not the clock or the deadline.

| Fixed policy after tick 160 | Strict normal /16 | Strict half gain /16 | Strict on both /16 | Both instructions normal, half /8 | Nominal normal, half /16 |
|---|---:|---:|---:|---:|---:|
| K: continue as planned | 16 | 0 | 0 | 8, 0 | 16, 6 |
| S: take over, repeat 20 ticks | 12 | 15 | 12 | 5, 7 | 16, 16 |
| L: take over, repeat 40 ticks | 0 | 16 | 0 | 0, 8 | 1, 16 |

Low-impact success equals strict here. S costs four normal successes and rescues 15 failed instructions. L costs all 16 normal successes and rescues 16. Thus the best *disturbed-only* fixed result hides maximum harm. Conversely the nominal endpoint gives S full credit under both conditions, concealing five strict failures. Neither result describes how an agent chooses. K and L are the only choices offered to the adaptive controller; S is an independently measured audit option.

| Policy, condition | Wall s | Sim s | Policy wait s | Camera s | Acquisitions + cache hits | Delegations returned / issued |
|---|---:|---:|---:|---:|---:|---:|
| K normal | 94.001 | 224 | 0.662 | 11.208 | 448 + 320 | 160/160 |
| K half | 98.337 | 224 | 0.657 | 11.130 | 448 + 320 | 160/160 |
| S normal | 92.657 | 224 | 0.612 | 11.279 | 448 + 256 | 128/128 |
| S half | 92.066 | 224 | 0.573 | 10.830 | 448 + 256 | 128/128 |
| L normal | 94.150 | 224 | 0.631 | 10.771 | 448 + 256 | 128/128 |
| L half | 106.013 | 224 | 0.738 | 11.928 | 448 + 256 | 128/128 |

Times are sums over 16 instructions per row. Camera time and policy wait are already in wall time; independent replay is not. Prior matched results are read from 404 (K normal), 406 (L normal) and 416 (K half); other fixed rows are 48 new physical runs with 48 independent replays. These are not contemporaneous speed comparisons, a cache on/off intervention, a real-time deployment test, or a comparison of six models. `dose460.check(data, phase)['timing'][arm][condition]` gives the timing components in ns (`condition` = `clean` or `gain`). The reader checks public evidence and seals, not private raw images or a new execution.

## What did the live controller choose?

**A real Qwen3-VL-8B-Instruct supervisor continued all 16 partially executed pushes. All 16 failed strictly. In the same states, all 16 could have been rescued by the available 40-tick correction.** The direct writing phase still began at tick 200 as scheduled. Returning control at a block boundary is not the same thing as intervening early.

| Measured condition | Early intervention | Strict | Nominal | Rescue / opportunity | Harm / risk |
|---|---:|---:|---:|---:|---:|
| Normal (413 reused) | 0/16 | 16/16 | 16/16 | n/a | 0/16 |
| Half XYZ after writer selection (460) | 0/16 | 0/16 | 6/16 | 0/16 | n/a |

[Prior 413](../codex-413-rua-live-takeover/README.md) reported 15/16 strict and 15/15 rescued when **the skill proposed zero translation**. That is a different intervention site from actuator attenuation; do not pool the two conditions or call their difference a pure dose response. In both experiments the supervisor answered a single progress question using the original instruction, two front images, the current wrist image and a measured change in hand depth. No fault label or downstream success was given. This is a constrained in-loop decision, not free-form planning. The motor is a fitted demonstrator, not an independent foundation VLA.

The two statement orientations split the instructions 8/8, not a crossover for each instruction. In both normal and half-gain runs, all eight “barely moved” statements drew false and all eight “substantial progress” statements drew true. Partial motion was **15.170–19.903 mm**. Seeing nonzero progress and knowing whether the remaining budget is sufficient are different. The old Boolean-to-action mapping never requested correction here. The failure is attributable to the measured decision path **relative to its viable alternatives**, not uniquely to visual perception, reasoning, training coverage or architecture. No case needed the audit-only option as its sole successful continuation.

| A (16 instructions each) | Wall s | Sim s | Policy wait s | Model round trip s | Generation s | Camera s | Captures + hits | Returns / grants |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Normal | 193.209 | 224 | 97.902 | 65.125 | 63.060 | 11.345 | 448 + 320 | 160/160 |
| Half XYZ | 196.823 | 224 | 97.618 | 65.483 | 63.522 | 11.962 | 448 + 320 | 160/160 |

Generation is inside model round trip, inside policy wait, inside control wall time. Never add these columns. The half-gain supervisor used 16 new queries, 16 new executions and 16 separate replays. Across fixed and adaptive branches: **64 new executions + 64 prior executions**, not 128 new tasks. All paired checks require the original physical outcome, not a post-hoc action substitution. [Input commitment](live.json) · [Pilot receipt](live-pilot.json.gz) · [Remaining receipt](live-rest.json.gz) · [Verification code](live460.py).

## Score another controller's recovery choices

Use one matched condition and one success definition per call. This **measurement reader** does not run a model, choose a branch, or certify physical equivalence. First verify the same world, instruction, observation/command prefix, budget, writer transitions, live reply, delivered actions and independent replay. A stochastic rollout that differs from the branch actually selected must not be explained by this deterministic decomposition.

1. Register the request order and branch sets before running. Example `manifest.json`:

```json
{"expected":["example"],"default":"continue","options":["continue","repeat"],"audit_only":["short"]}
```

2. Give the host's measured branch results and the actual executed choice and outcome in `rows.json`. These illustrative values are not experiment results.

```json
[{"request":"example","options":{"continue":false,"repeat":false},"audit_only":{"short":true},"selected":"repeat","actual":false}]
```

3. Run `python -I -S -B scripts/vla_diag_rua_recovery_menu.py manifest.json rows.json`. The example returns `outside_menu`, not `choice_miss`: neither authorized action worked. The auditor-only action never counts as live success. Missing, reordered, duplicate, non-boolean or inconsistent results are invalid, not failures. Use `score(manifest, rows)` for the same checks on Python objects.

`choice_miss` means some allowed action succeeded but the executed one failed. `unresolved` means all tested actions failed; it does **not** imply that no possible policy could succeed. `informative` is success on trials with both a successful and a failing available action. `rescue` is success among these trials when the default failed; `harm` is failure when the default succeeded. No opportunity gives `rate: null`. Keep each numerator and denominator. Branch attribution does not identify a training or architecture cause.
