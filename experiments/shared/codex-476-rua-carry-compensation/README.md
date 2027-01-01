# Carry compensation: correct perception, useful repair, and time to act

A camera-only supervisor answers one question about a movement already in progress. We distinguish three tests: did the object actually travel far enough, did the chosen continuation help, and would the answer have arrived with any action budget left? A correct measurement need not pick the best continuation.

## What ran

The four [475 pilot](../codex-475-atlas-relational-carry/README.md) starts were fixed before scoring those controls. At each start, the two target objects and two relative directions yield four instructions. The tests use a known, task-specific demonstration as a lower-level skill, not a general policy that planned a new grasp. At 20 Hz, we zero only the two planar channels of the normalized seven-float command starting at tick 129 (zero based), for either two or nine ticks. At tick 146 we either continue the original skill or overwrite eight planar commands with the original values at 129–136. Neither option adds time. Each of the 32 handoffs has **two physically executed and independently replayed branches**, not a simulated outcome inferred from an answer.

Both siblings have identical pre-decision commands, state and measured signal prefixes, and the same three input images byte for byte. Each branch uses five camera reads: two initial for admission, then front after 125 ticks, front and wrist after 146. Only the last three images and the verbal task and question reach the supervisor. No pose, clock, failure label or answer from another question is available. A single Qwen3-VL-2B-Instruct checkpoint answers both “at least 6.5 cm” (primary) and “less than 6.5 cm” on each state. The instructions refer to the original line between objects; the progress check uses signed displacement between the pictured instants, not travel from reset. An answer indicating insufficient progress selects the patch.

These are **offline model calls** joined to an exact table of real physical outcomes. This is not an online closed-loop score. For timing only, charge the round trip in whole 50 ms ticks; at least one of eight ticks remains iff the reply took at most 350 ms. No late reply is treated as a real-time recovery. No independent sample count is inferred from the two wordings.

## Results on this panel

| Choice or wording | Patches | Strict | Rescues vs continue | Harms vs continue |
|---|---:|---:|---:|---:|
| Always continue | 0/32 | 16/32 | 0/16 | 0/16 |
| Always patch | 32/32 | 16/32 | 16/16 | 16/16 |
| Measured displacement below 6.5 cm (privileged) | 16/32 | 32/32 | 16/16 | 0/16 |
| 2B: at least (primary) | 0/32 | 16/32 | 0/16 | 0/16 |
| 2B: less than | 32/32 | 16/32 | 16/16 | 16/16 |

All 64 branches passed the nominal final window. Strict and tolerant process decisions agreed. At two missed ticks the measured displacement ranged from 65.305 to 67.276 mm and only continuing worked. At nine it was 36.965 to 40.259 mm and only patching worked. The measured threshold matches the better branch in this particular support table. It is not a general recovery oracle.

For either wording the supervisor measured progress correctly in 16/32 cases. For **0/16 instructions** did the decision change when the amount of lost motion changed; for **32/32 states** it changed when the predicate was complemented. Neither wording passed both levels for any instruction. This is a response pattern on these images under constrained decoding, not evidence about a model's architecture or training. The input does not include a calibrated ruler. On this CPU the 64 calls took 434.709 s in aggregate, 6.178–7.194 s each; **0/64** met 350 ms. These are calls, not 64 independent tasks. See the [paired outcomes](ledger.json) and [summary](report.json).

## Recount without a simulator

Python 3.10+ standard library, from repository root. Both scorers check the public evidence. The second shares registration checks but reconstructs the motion decisions from the interval judge, decimal projection and SQL rather than trusting the published totals. SHA-256 is over canonical JSON without the terminal newline.

```sh
python -B -I -S scripts/vla_diag_rua.py example carry-compensation --text
python -B -I -S experiments/shared/codex-476-rua-carry-compensation/score476.py example --expect 3d251132ef20c0a605a3639ba3c5be2d99aa78f580f62c2bcd16558413ed8cc5
python -B -I -S experiments/shared/codex-476-rua-carry-compensation/audit476.py --expect 3d251132ef20c0a605a3639ba3c5be2d99aa78f580f62c2bcd16558413ed8cc5
```

## A different supervisor

A trusted evaluator with authorized access to the original images can use the exact registered input packets. The public commitments are sufficient for rescoring, **not** for reconstructing the private images, running another model or replaying the private tapes. To run a fresh policy on your own simulation use the [public carry entry](../codex-477-rua-carry-entry/README.md) instead.

The response file contains exactly `actor`, `questions` and `answers`. Supply an independently established actor digest and the question registration digest. Use [the registration order](questions.json); each answer must have `header`, `packet`, boolean `value`, positive integer generation `ns` and inclusive `wait_ns` with `ns <= wait_ns < 120000000000`. Record the canonical response digest independently. The CLI refuses incomplete matches. Response scores are not identity certification.

```sh
python -B -I -S experiments/shared/codex-476-rua-carry-compensation/score476.py score submission.json --actor ACTOR_SHA --seal RESPONSE_SHA --inputs 060a4f18cadf7646fe90bdbadc6eabfd39595f76e2b770cf28e00acab67474a3 --support 9c14a56cbb5d540d66050413e43e9bbcce56abc1cd3546acf2560235fbd9223b
```
