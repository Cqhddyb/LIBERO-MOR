# Did the robot recover, or did the controller just hand back on time?

[Open Control](../../../docs/vla_diag_rua_open_control.md) · [Reader](paired333.py) · [Tests](test_paired333.py)

**Count the right unit.** A policy may return a hundred ten-tick grants, reclaim control twice, issue different commands on two requests and save neither one. A return is a protocol event. A gain is a matched request that failed in the reference arm and succeeded in the other. It is not a claim that one specific action caused the success.

Run the two completed panels **separately**, from the repository root, with Python 3.10+ and NumPy. No simulator, image archive or weights are needed. The commands first verify each panel with its original source reader. Neither is a pretrained-model comparison.

```sh
D=experiments/shared/codex-333-rua-open-control
python -B -I "$D/paired333.py" --example 338
python -B -I "$D/paired333.py" --example 339
```

Read `endpoints.strict` and `endpoints.tolerant` separately. The four positions in `patterns_ABCD` are A direct, B fixed skill, C full-window hybrid and D mid-window takeover. For example `1001` means A and D succeeded, B and C failed. The same request is a gain for C→D, not four independent samples. `by_reference.direct_only` answers how often C or D succeeded on requests on which only direct succeeded among the two pure arms. The other strata keep cases where both pure arms passed or both failed. These are descriptive subsets of the full denominator, not a ceiling or a ranking.

Each `paired` comparison is **reference → candidate**. The denominator for gains is the number of reference failures; the denominator for losses is the number of reference successes. An empty denominator yields `null`, not 0%. Use the full comparison first. `changed_CD_strict` is a secondary diagnosis restricted to requests where C and D actually issued different commands. It may reflect different later observations too. `takeover` distinguishes returned skill grants in D, returns with time left, actual reclaims, and requests with different writers or commands across C and D. Multiple grants on a single request do not enlarge the request count.

| Separate control panels | Observed strict patterns | What the totals miss |
|---|---|---|
| [338 · fixed path](../codex-338-rua-crossed-handback/README.md) | `1111`, `1000`, `0100`, `0000`, one each | A and B each pass 2/4. Switching from B to A saves one request and loses another. |
| [339 · first-frame routing](../codex-339-rua-visual-handover/README.md) | `1111` twice, `1011`, `1000` | Both C and D preserve the two B successes. Of two A-only successes, each recovers one. |

`by_request` maps each result back to the registration digest and the zero-based tick at which the writer or actual command first differed for C versus D. A missing difference is `null`. Each experiment has only two independent starting layouts and four paired requests. Do not compare these two panels as if only one factor differed.

## Apply this to another deterministic panel

1. Before collecting, keep an ordered list of `oc.pin(registration)` values, one per request. Record the full list and its own digest separately. Use one pair of actors throughout, a fixed trial order, and a deterministic simulator and judge. The two endpoints must always be available. Do not silently omit invalid requests to obtain a complete panel.
2. Verify the host records, exact action replay and task predicate separately, with your own trusted evaluator. For each request supply its original `transport` dictionary (`registration` and four `arms` in the registered rotated order), its independently retained `seal`, and `verdicts` keyed by the four `wire['key']` values. See `from_audit` for a working adapter. Each verdict has `receipt` (digest of that full wire receipt), `replay` (digest of the verified physical replay), `strict` and `tolerant` (booleans). A missing result, actor self-report or digest alone is **not** an independent evaluation.
3. Use `summarize(plans, cases)` in process, or export the ordered lists as JSON with separate trusted digests (`oc.pin` over the decoded lists, not over the file bytes):

```sh
python -B -I "$D/paired333.py" --panel cases.json --roster plans.json --plan "$PLAN" --seal "$SEAL"
```

The generic reader checks internal consistency and the registered denominator. It has no way to attest the source, prove that a replay happened, or judge task truth from a digest. For unverified or stochastic sessions, do not use this deterministic paired card. A null `score` is intentional: protocol integrity, strict completion and low-impact completion are not interchangeable.
