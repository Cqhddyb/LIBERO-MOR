# At the first changed command, was there still contact with the target?

[Paired outcomes](paired333.md) · [Reader](contact333.py) · [Five separate cards](contact-cards.json) · [Registration](../2026-12-31-codex-333-rua-open-control.md)

**中文**：先验收四条物理轨迹，再看首次真正改令之前的共同记录。换了写入方不一定改了命令。双指连续接触不是举升证明；失去接触不等于掉落，也可能是正常释放。开放夹爪后的空档与持续发闭爪指令时的空档分开报。状态仅供事后诊断，不给工作端，不能当成新的成功条件。

```sh
D=experiments/shared/codex-333-rua-open-control
python -B -I "$D/contact333.py" --example 341 --text
python -B -I "$D/contact333.py" --example hold2 --text
python -B -I -m unittest discover -s "$D" -p 'test_contact333.py'
```

Omit `--text` for all timings and counts in JSON. Run at repository root with Python 3.10+ and NumPy. No weights, GPU or simulator. The reader first verifies the complete archived sources, including **both** sensor conditions for either hold example. No new trajectories.

## Observed contrasts, not a pooled score

B = fixed skill, C = whole-window hybrid, D = early takeover. `BD` and `CD` compare D to B and C respectively. A = direct. Four-arm input and event prefixes are checked on **all six** pairs. Each cell below reports the number of requests where commands changed, then the pre-command contact and the strict outcome among those changed. All unchanged requests remain in the JSON and in the overall outcome counts.

| Example | B → D | C → D |
|---|---|---|
| [338](../codex-338-rua-crossed-handback/README.md) | 2/4 bilateral; one loss, one joint failure | 2/4 bilateral; two joint failures |
| [339](../codex-339-rua-visual-handover/README.md) | 2/4 bilateral; one gain, one joint failure | 2/4 bilateral; one joint success, one joint failure |
| [hold1](../codex-339-rua-visual-handover/hold.md) | 2/4 bilateral; one gain, one joint failure | 0/4 changed; no timing contrast |
| [hold2](../codex-339-rua-visual-handover/hold.md) | 2/4 bilateral; one gain, one joint failure | 2/4 bilateral; one gain, one joint failure |
| [341](../codex-341-rua-physical-pipes/README.md) | 1/2 closed-command gap; joint failure | 1/2 closed-command gap; joint failure |

**Read the time axis carefully.** In 341's second layout the first different C/D command was **150**, before which neither arm had touched butter for **50 steps (2.5 simulated seconds)**. No later contact followed. The earliest difference between *any* two arms was command **140**, a different comparison. In 338 and 339 the changed B/D cases had bilateral contact at the decision, yet losses and gains both occurred across these different benchmarks. Contact is evidence about timing, not a guarantee of useful intervention. The 339 sensor variants reuse the same requests, and 341 uses inputs seen by its visual fit. These are descriptive reanalyses of small controls, not independent tests of a new causal hypothesis.

## Attach to your own single-target quartet

1. Use the [paired panel input](paired333.md) with independently verified replay and strict/tolerant verdicts. The external evaluator must verify that all four arms share a request, physical target, action convention and reset. Never use a worker's claimed result. The reader cannot verify a simulator from hashes.
2. Keep the original ordered array of plan digests. In the results array wrap each original case as `{"case": original_case, "streams": streams_by_trial_key}`. For each of its **four** trial keys supply `replay` (same commitment as in the verdict), `states` (280 ordered post-command state digests), and three 280-character strings `contact`, `closing`, `goal` from the organizer. `contact` is for the designated target only: `0` no robot contact, `4` robot contact without fingers, `5` or `6` one finger, `7` both. `closing` is `1` for an executed close command, `0` for open; **not** a measurement of finger aperture. `goal` is the actual post-step predicate (`1` satisfied, `0` not). Missing, neutral or unobserved signals are not zeros: do not submit as eligible. No poses or images are required.
3. Retain the roster digest before evaluation and the complete results digest after independent judgment, separately from the submission. Use `oc.pin` (canonical JSON) for each. Run `python -B -I "$D/contact333.py" --panel wrapped.json --roster plans.json --plan "$PLAN" --seal "$SEAL"`. In Python use `summarize(plans, items, plan, seal)`. Do not select only cases where D changed the outcome.

Command indices start at zero. If the first difference is command `k`, exactly `k` common actions have been executed. `before` uses **only samples 1 through k**. `unchanged` has no split or gap denominator. `unconfirmed` means no completed three-consecutive-sample bilateral run yet. After such a run, `bilateral` and `other_contact` describe the current sample only. `gap_closed` means no contact now and only close commands since the last touch; `gap_opened` means at least one open command during the gap. Exact gap length is reported without a tuned cutoff. A single missing contact sample is not proof of a slip. `after` starts at step `k+1`; the three-sample indicator requires three wholly new samples. `recontact` applies only to the two gap classes. It is not a regrasp or successful recovery. A predicate reached once is not a terminal success. All timings use the fixed 20 Hz simulator, not latency or wall time.
