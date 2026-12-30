# Did the retry score move in the right direction?

[Registration](../2026-12-30-codex-304-rua-paired-readout.md) · [Original live trials](../codex-300-rua-live-split/README.md) · [Reusable reader](../../../scripts/vla_diag_rua_paired_readout.py) · [Results](readout.json)

**The 8B supervisor never selected retry. That did not mean its readout was constant.** With identical user text the retry margin was **lower** on the wrong placement in 190 of 290 eligible comparisons, unchanged in 38, and higher in 62. In particular, moving a single decision threshold cannot make the lower-scoring wrong placement trigger a retry while keeping the higher-scoring correct placement untouched. No thresholds were fitted and no actions were replaced.

This is an exploratory follow-up after seeing the behavior totals. We used the original first-return logits, not new queries, shifted images or corrected prompts. The margin is `logit(true) - logit(false)` before a fixed two-token decision. A difference below is the wrong-bin margin minus the ready margin. Positive is the desired direction; it does not imply either action was correct.

| Split and quantity held fixed | Eligible / all pairs | Higher / tied / lower | Median difference | Both actions correct | Both differences positive at one reset |
|---|---:|---:|---:|---:|---:|
| Development: instruction | 6 / 8 | 3 / 0 / 3 | −0.50 | 0 / 6 | 0 / 3 |
| Development: front and wrist images | 7 / 8 | 4 / 0 / 3 | +0.25 | 0 / 7 | 0 / 3 |
| Transfer: instruction | 290 / 292 | 62 / 38 / 190 | −0.50 | 0 / 290 | 1 / 145 |
| Transfer: front and wrist images | 291 / 292 | 122 / 11 / 158 | −0.75 | 0 / 291 | 0 / 145 |

At each reset, two first dispatches produce two observations. Each is shown with both opposite instructions. For a complete square with one confirmed wrong placement and one ready placement along **each** axis, sum the two wrong margins and subtract the two ready margins. This cancels a constant bias specific to an instruction or an image. The contrast is positive / tied / negative at **6 / 8 / 131** transfer resets (median −1.00; 145 eligible out of 146). The three eligible development resets are all negative. An unresolved image can remove two fixed-instruction pairs but only one fixed-image pair. Neither the transfer denominator of 584 nor any physical outcome changes.

Both views change together. A different first trajectory changes more pixels than the intended placement. These are **not** independent pairs, calibrated probabilities, a causal diagnosis of training vs architecture, or proof that the model did not see the object. A future polarity control would need new registered prompts, an explicit mapping from answers to actions and a fixed physical budget; flipping past answers is not a measured agent.

## Apply to another worker

From the repository root, with Python 3.10+ standard library:

```sh
D=experiments/shared/codex-304-rua-paired-readout
python -B -I -S "$D/read304.py" verify
python -B -I -S -m unittest discover -s "$D"
```

For your own evaluator, call `summarize(rows)` in the [reader](../../../scripts/vla_diag_rua_paired_readout.py) with one dictionary per cell. Include only `reset`, `instruction` (digest of the exact prompt), `frames` (digest of the ordered view hashes), `state` (`ready`, `wrong_bin`, `unconfirmed` or `ambiguous`), `answer` (`true`, `false` or `INVALID`) and `logits` (`[false_score, true_score]`, larger wins, ties invalid). The first three must be nonempty strings. Use `None` for every `logits` field when unavailable. This preserves paired behavior and returns null score diagnostics; do not fill missing logits with zeros. A partial square, selective score reporting or an action inconsistent with the stated decoder fails closed. The host must first validate delivery and the physical labels. Never reveal the judge or the reset ID to the worker.
