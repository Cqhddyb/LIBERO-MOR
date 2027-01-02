# RUA path judge: when is a task actually complete?

[中文实验记录](../2027-01-02-codex-490-rua-path-judge.md) · [Recorded robot paths](../codex-489-core-long-robot-witness/README.md) · [Results by group](summary.json) · [Portable stream judge](adapter490.py) · [Scorer](../../../scripts/vla_diag_rua_path_judge.py)

**只看当帧，14 条轨迹的终局判决可以一条不错，却把 10 条成功都提前了 450 ms。** 如果代理收到“完成”就结束执行或交还控制权，过早发信号值得单独测。这里验证的是信号发出的时机，没有让机器人实际提前停下，不能由此推断提前交还一定会掉分。

## Run the regression before evaluating a policy

```sh
python -B -I -S scripts/vla_diag_rua.py example path-judge --text
python -B -I -S scripts/vla_diag_rua.py example path-judge --out motion-results.json
```

Python 3.10+ standard library only. No model, network, GPU or simulator is required. The full card includes `judges.<name>.paths`, with the first wrong step, the submitted and expected first success, per-window error counts and terminal decisions. `strata` separates the five two-plate paths, five final microwave paths and four earlier microwave development failures. Those failures share a start with a successful path. The 14 executions are **ten different starts on two tasks**, not a model sample or a blind validation set.

| Deliberate implementation choice | Strict final false accepts / rejects (14) | Strict extra / missed windows | First strict signal | Separate sustained tilt alert |
|---|---:|---:|---|---|
| Reference | 0 / 0 | 0 / 0 | All match | All match |
| Default goal, not changed goal | 0 / 10 | 0 / 352 | 10 missing | All match |
| Single frame, no hold | 0 / 0 | 90 / 0 | 10 early by 9 ticks | All match |
| Remember a separate 10-tick certificate for each clause | 1 / 0 | 15 / 0 | 1 spurious | All match |
| Use relaxed verdict as strict | 0 / 0 | 51 / 0 | 5 early by 10–11 ticks | All match |
| Check tilt only on bystander finger contact | 0 / 0 | 0 / 0 | All match | 805 windows missed, 3 terminal misses |

At 20 Hz each time step is 50 ms of **simulated** time, not inference latency. The reference asks at each step 10 through 520 whether the latest ten steps meet the criterion. Windows overlap: 14 × 511 = 7,154 questions for each completion channel, 9 × 511 = 4,599 for bystander posture. The final step is one of those windows. No extra trials or independent samples are implied. These are deliberately faulty implementations, not attributed to any other system.

- On `oven2-dev` the cup was inside at 237–282 and the door closed at 486–520. Remembering individual ten-tick certificates would first return relaxed success at 495 and strict at 506 even though the predicates **never held together**. Verify simultaneous completion at hand-back and again at the end.
- Touching the allowed microwave after closing it is compatible with relaxed completion but not strict. Replacing strict with relaxed would even make five unavailable follow-ups appear observable. We report the next twenty steps after the **first** strict window, with `null` for no such window or insufficient remaining time. Compare first-step fields to distinguish these cases. The follow-up is derived from the submitted strict stream, not a separate required answer.
- For the microwave only, the other cup started upright. We flag sustained axis deviation >30° over the whole ten-step window, including without finger contact. This does not change success and does not establish collision causality or damage. On the two-plate task, both tracked cups are requested; this bystander check is **not applicable**, not a clean bill of health for every object.

## Test your evaluator, not your policy

```sh
python -B -I -S scripts/vla_diag_rua.py judge-export --motion --out motion.json
python -B -I -S experiments/shared/codex-490-rua-path-judge/adapter490.py motion.json answers.json --pin 828be889521ca2d8c95e752f9c7f889347fdfaeb0ac75bbabcd6cd1a3927ad63
python -B -I -S scripts/vla_diag_rua.py judge-score --motion --ledger answers.json --actor de13993feeb9755b698b354b097f28d36e790dfb44e9b7c0430714c7116c99c1 --seal c2619ae121c290e9d6ba67c894a38e46e23237a70180b5dfbc29a3ca5331d763 --text --out checked.json
```

Keep the event streams on the evaluator side. Copy the standalone adapter and replace `Judge`, which receives the request and then just the **current** frame via `observe()`. Reset per path. Return `None` before step 10; from step 10 return three Python booleans (last one `None` when not applicable). Use your own actor and seal printed by your adapter, and unused output names. The example commits its LF-normalized source. For multiple files independently commit the complete code and configuration. Commitments identify data, not authorship; this open test cannot prove a third-party implementation did not look ahead.

- `atoms` keys identify the predicates. Use `required`, **not** `default_required`. Each frame needs both atoms; strict forbids all monitored finger contact; relaxed only forbids `nonreceiver_contact`. No report from a skill can override the physical evidence.
- The input file carries 520 chronological bits per applicable signal. Submit `rua-path-judge-v1-answers` with `kit_sha256`, `judge_sha256` and exactly one `{id, strict, relaxed, bystander}` per path. Each verdict string has **511** binary characters, the first corresponding to step 10. Use JSON `null` for the absent bystander. Hash canonical ASCII JSON (sorted keys, separators `,` and `:`, no whitespace or newline) with SHA-256. A new answer order needs a new seal. The scorer loads data only. No submitted code runs in the scoring process.
- Without `--motion` the same CLI still uses the [static request, writer and self-report tests](../codex-488-rua-request-judge/README.md). Those kits are intentionally incompatible. For learned two-skill retention with a separate local support criterion, see [271](../codex-271-rua-subgoal-cache/README.md); do not merge the counts.
