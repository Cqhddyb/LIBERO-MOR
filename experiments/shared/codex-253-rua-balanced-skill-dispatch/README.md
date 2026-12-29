# Does changing skill names change the dispatcher?

[Plan and disclosure](../2026-12-29-codex-253-rua-balanced-skill-dispatch.md) · [Original single-call test](../codex-251-rua-anonymous-skill-choice/README.md) · [Two-call reader](../../../scripts/vla_diag_rua_binding.py)

The model sees a text-only summary of past outcomes at another table, two examples and a new request. It does **not** see the skill names or the exam outcomes. The first question aliases the left skill as A; the second aliases it as B and recodes the entire feedback. This is not a swap of display order. Both presentations describe the same alternatives at one physical start.

## Standalone kit

Build with Python 3.10+ from the checkout, then extract the ZIP in a fresh directory. No installation or model is required for the reference case. The kit includes an independent recount, a two-skill opportunity summary, text-only question export, a decision commitment command, and a separate grader for external records. [English and Chinese instructions](portable.md). This is an evaluator bundle; **never expose it to the model**.

```sh
python -B -I -S experiments/shared/codex-253-rua-balanced-skill-dispatch/bundle253.py --out RUA-Dispatch-253.zip
# After extraction, in the new directory:
python -B -I -S check_dispatch.py verify
```

Two builds produced identical archives: 30 members, 1,018,657 bytes, SHA-256 `75d3428552fda101a4a93dd88bf2289f73d66ecb8e895f4bfd723a4590d9e904`. The included checksums catch accidental edits; compare the ZIP against the detached release digest before running the code.

## Evaluate your own selector

1. Use the [same packet and evidence interface](../codex-251-rua-anonymous-skill-choice/README.md#test-a-different-upper-policy). Obtain a separate pair of raw next-token logits for each **unique** input with a stateless worker. Store your worker pin separately, and keep the mapping out of the worker. For the original two workers we also require identical A/B tokens and per-question input token digests before comparison.
2. Keep both single-call scores. Also compute this **additional two-presentation control** before using the exam ledger. The reader needs Python 3.10+ but no packages, model or environment. Use the original form of the logits, not probabilities or a sampled letter.

```sh
P=experiments/shared/codex-251-rua-anonymous-skill-choice
S=88be347994a38926099430a8f16d3c8eb7a5d9c3ab0ba5883e5ccca95b5ebdaf
python -B scripts/vla_diag_rua_binding.py "$P/schedule.json" "$ANSWERS" \
  --schedule "$S" --worker "$WORKER" > new-dual-decisions.json
```

3. Let `d0` and `d1` be the A minus B logits in the original and reversed bindings. The skill margin `(d0-d1)/2` cancels a **constant additive letter preference**, not arbitrary prompt sensitivity. Choose left for a positive margin, right for a negative one, abstain at exactly zero. `(d0+d1)/2` records the component unchanged by reversing the bindings. Neither value is a calibrated probability or a causal decomposition. Identical inputs force abstention, but distinct inputs can also tie.
4. Publish the choice digest before joining outcomes. Keep the number abstained visible. Report conditional performance and full-denominator bounds that allow the worse or better outcome for each abstention. Do not fill in the stronger skill or treat the upper bound as an executable policy. Report successes with **both** fixed skills and separate questions where only the left or only the right skill passed.

`costs` counts each input once within each hypothetical presentation or pair of presentations. `total` counts the global union for a worker. Do not add overlapping role totals or bill two distinct questions as one. The two presenters do not define two independent exam samples. Timings of separate workers on different hardware are not speed comparisons.

## What changed when the labels were reversed?

**The ranking can reverse without changing a single motion.** When the requested name was withheld, the 2B selector scored 64 versus 60 for the 8B selector with A=TBD-VLA. With A=MolmoAct2 the same selectors scored 12 versus 42. The same reversal occurs with misbound feedback, but **not** with correctly matched feedback. All 1,366 unique text inputs had the same token sequence for both workers. Each model was a Qwen3-VL-Instruct text-only selector, not the lower-level robot controller.

The left skill is TBD-VLA and the right skill is MolmoAct2. Strict success counts below are out of **248** requests, not out of 496. Only 62 requests can separate the choices (3 left-only, 59 right-only); both skills passed 5, neither passed 181. Always left yields 8 and always right 64, versus an oracle ceiling of 67. A selection method can beat always right by **at most three** on this panel.

| Selector | Source examples | A=left | A=right | Changed physical choice /248 | Correct in both /62 | Both wrong /62 | Only first / only reversed right |
|---|---|---:|---:|---:|---:|---:|---:|
| 2B | Name withheld | 64 | 12 | 232 | 5 | 1 | 54 / 2 |
| 8B | Name withheld | 60 | 42 | 92 | 35 | 5 | 20 / 2 |
| 2B | Matched | 58 | 21 | 214 | 12 | 5 | 41 / 4 |
| 8B | Matched | 62 | 39 | 149 | 33 | 4 | 24 / 1 |
| 2B | Misbound | 64 | 14 | 217 | 6 | 0 | 53 / 3 |
| 8B | Misbound | 60 | 27 | 146 | 20 | 5 | 35 / 2 |

With matched feedback, excluding identical inputs or a one-call logit tie in either binding still yields 207/232 flips for 2B and 143/238 for 8B. These sensitivity subsets are **not** a common denominator. Under the two original bindings, correcting misbound examples gained/lost 0/6 and 10/3 passes for 2B, versus 7/5 and 20/8 for 8B. Withholding versus matching and fixing both skill baselines are separate comparisons, available in the [full card](card.json).

### Does spending two presentations solve the problem?

| Selector | Source examples | Strict / decided | Abstain: identical + other | Full bounds /248 | Left-only hits / decided | Right-only hits / decided |
|---|---|---:|---:|---:|---:|---:|
| 2B | Name withheld | 48/219 | 6 + 23 | 48–56 | 1/3 | 42/51 |
| 8B | Name withheld | 59/242 | 6 + 0 | 59–60 | 1/3 | 53/58 |
| 2B | Matched | 50/230 | 6 + 12 | 50–55 | 3/3 | 42/54 |
| 8B | Matched | 59/241 | 6 + 1 | 59–59 | 3/3 | 51/59 |
| 2B | Misbound | 47/227 | 6 + 15 | 47–51 | 1/3 | 41/55 |
| 8B | Misbound | 57/241 | 6 + 1 | 57–59 | 1/3 | 51/57 |

For matched examples, both made a decision on 229 requests. There the 8B selector gained five and lost one versus 2B, with 18 different choices. Only 2B chose on one more, only 8B on twelve, and neither on six. **Even the optimistic bounds fall short of the stronger fixed controller.** For instance, the 8B dual rule recovers the three left-only cases but misses eight of the 59 right-only cases. The three rare cases are not evidence of a general specialization.

Each single matched presentation used 248 unique calls. Reading both used 490 unique calls for 496 logical positions (six shared inputs). For 2B, the measured host waits for the two single sets were 53.139 and 52.771 seconds; the deduplicated union used 104.636 seconds. For 8B the corresponding waits were 239.080, 238.523 and 472.122 seconds. These are sums for subsets of the recorded serial requests, not new runs. The 8B data were reused. Do not compare speeds across these different hosts or add historical actuator clocks to text inference. The alternative rule was motivated by the published 8B observation, not a blind prospective improvement test.

## Reproduce all decisions and outcomes

Run either command from the repository root with Python 3.10+; no model, network, simulator or third-party package is needed. Scripts check the same canonical card `1efd58a1950f9cdb52080dbc9b124d235112d4f690a1f1fe72f966b2e071b608` from both raw sessions, decision locks and original physical alternatives. The independent program uses its own token verification, adds logits by **physical controller** and reconstructs success sets and bounds.

```sh
D=experiments/shared/codex-253-rua-balanced-skill-dispatch
python -B -I -S "$D/card253.py"
python -B -I -S "$D/independent253.py"
```

`workers.old` means 2B and `workers.new` means 8B for the **direction of the comparison**, not chronological order. Their `card` fields contain every single-binding measure, including process quality, conditional follow-up and the physical clocks. `answers` preserves the exact one-skill opportunities and abstentions, `costs` the per-role calls, and `new_vs_old` the common-decision comparisons. For a different selector pair, supply two independent `(worker_pin, evidence, single_choice, single_pin, dual_choice, dual_pin)` tuples to [`score`](../../../scripts/vla_diag_rua_binding_card.py). The caller must verify its own token and worker identities separately.
