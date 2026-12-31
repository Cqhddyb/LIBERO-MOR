# 如果当时交权，最后还会成功吗？

**11 条原先失败的请求真的能救回；另有 2 条本来成功，改交小脑反而失败。** 这两类缺一不可。适合本面板的改进方向是分清该不该交权，而不是要求每道题都交权。现有的评分差异不证明是训练覆盖不足或架构缺陷。

[登记与范围](../2027-01-01-codex-377-rua-delegation-counterfactual.md) · [原始三轨实验](../codex-374-rua-visual-triad/README.md) · [逐题对照](requests.csv) · [严格上下界](summary.json) · [补充物理收据](forced.json.gz)

## What changed

The original three-way card measures the full upper proposal, the full skill, and a margin-gated hybrid with feedback hand-back. A successful **full** skill trajectory is not evidence that a **returned** trajectory would succeed. We therefore intervened only on the initial permission bit. We retained the same two proposed command tapes, observed current hand height to trigger return and resumed the original upper suffix at its current tick index. We did not consult the stored skill outcome or its future state to control the new run.

| Grant evidence | Requests | Original Hybrid strict | Always grant then return, strict |
|---|---:|---:|---:|
| Already granted in the measured Hybrid | 11 | 10 | 10 |
| Not granted, both proposals byte-identical | 8 | 7 | 7 |
| Not granted, proposals differed; new physical branches | 13 | 2 | 11 |
| Total | 32 | 19 | 28 |

Only 13 missing branches were executed, not another 32 episodes. Before execution all 33 candidate splice hashes per missing branch were checked against other runs at that reset. All 13 returned on a measured rise at zero-based tick 241, matching the predeclared prefix prediction. State and contact signals agreed with the real full skill through the entire shared prefix. All 13 complete trajectories matched independent physics replay. The 8 identical cases reuse outcomes only: they contribute no artificial hand-back timing or delegation counts.

- The 11 missed rescues span 3 main-table and 8 study-table requests. The two detrimental switches were both main-table butter requests (reset / role 1/0 and 3/0). Under the actual margin rule the direct option was retained on both. Counts 11 and 2 are **gross** changes; the net difference from the observed Hybrid is +9 out of 32. On these particular commands all 32 returned-branch strict verdicts agree with the full Skill verdict; this does not mean the returned trajectories are byte-identical or that return is always harmless.
- Relative to **all Direct**, always granting gains 19 and loses 2. The number of strict successes if one always grants went from an identification interval of [17,30] to 28. Retrospectively picking the successful choice where one exists went from [19,30] to 30. The last number is a hindsight bound **only for these two initial choices under this return rule**. It is not a trained selector or a measured policy. Two-way successes per 16 resets: Direct 1, original Hybrid 5, full Skill 13, always grant 13, retrospective choice 14.
- This is a post-hoc response to the published results, not an independent test split or a threshold search. No model calls, image acquisition or inference waits were repeated. This does not add a fourth latency-matched entry, 13 new tasks, or a score on a different benchmark. Keep the original three-arm card and the supplementary intervention separate.

## Recount, Python 3.10+, no simulator or checkpoint

```sh
python -B -I -S experiments/shared/codex-377-rua-delegation-counterfactual/read377.py --verify
python -B -I -S experiments/shared/codex-377-rua-delegation-counterfactual/test377.py
```

The [reader](read377.py) first validates all original evidence and the [roster](plan.json), then checks command hashes, physical prefixes, feedback, hand-back, step counts, replay digests and the same strict judge. The original host additionally checked each proposal and actual command byte against private raw records. Public hashes cannot independently authenticate the host. No physical permission remains active; never rerun a spent key.
