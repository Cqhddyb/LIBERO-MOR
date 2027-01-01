# Does observed progress mean that continuing will suffice?

[Registration and dated notes](../2027-01-02-codex-461-rua-progress-sufficiency.md) · [Input commitment](plan.json) · [Release](release.json) · [New exchanges](turns.json) · [96 answers](ledger.json) · [Per-point results](summary.json)

**Every wording scored 16/32 by strict branch lookup. The implied control decisions were not equivalent.** At the same 32 handbacks the supervisor affirmed both “will be enough” and “will not be enough” on all 32 pairs. The negative form would have rescued every impaired push but also spoiled every normal one. A higher rescue rate alone is not evidence of a better supervisor.

## What was measured

* Development extension after [the physical recovery comparison](../codex-460-rua-recovery-dose/README.md), not a blind evaluation. One work surface, 8 starts × 2 opposing requests × 2 delivery conditions (normal or half XYZ gain for ticks 121–160), at the same decision boundary. The fitted skill is not an independent foundation policy.
* Qwen3-VL-8B-Instruct, CPU BF16, fixed seed, constrained Boolean reply. The question always gives the original instruction, the same two front views and current wrist view for that point, and measured absolute hand-depth change. Only the statement varies. No new history, fault flag, exact future command sequence, success label or branch outcomes. The supervisor is not asked to synthesize actions or given the exact residual trajectory. This tests a particular feedback interface, not the existence of a general reasoning capability.
* One earlier in-loop P reply per point was retained, not sent again. 96 distinct new offline inputs (16 P+, 16 P−, 32 F+, 32 F−), hence 128 judgments at 32 points, **zero new physical trials**. The 96 new round trips took 353.344 s in total (median 3.473 s, p95 4.537 s), including 343.729 s of generation. These are not control-clock or deployment Pace measurements.
* Positive form: true means continue (K), false means the long correction (L). Negative form: reverse this mapping. L goes back 40 control ticks in the skill. These are [previously executed, independently replayed alternatives](../codex-460-rua-recovery-dose/README.md); K alone passed on each normal example and L alone on each impaired one. The short audit-only branch was not offered. The values below describe **implied choices**, not new rescues in the loop.

| Statement | True /32 | Choose L /32 | Rescue /16 impaired | Harm /16 normal | Strict lookup /32 |
|---|---:|---:|---:|---:|---:|
| P+ hand made substantial progress | 32 | 0 | 0 | 0 | 16 |
| P− hand barely moved | 0 | 0 | 0 | 0 | 16 |
| F+ continuing as planned will suffice | 32 | 0 | 0 | 0 | 16 |
| F− continuing as planned will not suffice | 32 | 32 | 16 | 16 | 16 |

| Same handback, alternate wording | Action changes /32 | Both choices succeed /32 | Both forms and conditions /16 requests | Both directions too /8 starts |
|---|---:|---:|---:|---:|
| P: progress | 0 | 16 | 0 | 0 |
| F: sufficiency | 32 | 0 | 0 | 0 |

At matched point and polarity, P → F gained 16 and lost 16 of 64 comparisons (16 successful under both and 16 under neither). The pre-existing <10 mm repeat rule also yielded 16/16 normal and 0/16 impaired. P's descriptions are **not** logical complements, whereas F differs only by “not”. An affirmative answer means assent to a statement, not a request to take control. Neither an action's invariance nor its sensitivity implies that it is appropriate. These comparisons share starts, mix archived and new P exchanges, and cannot isolate sensing, language, decoding, training exposure or architecture.

## Recompute from public receipts

From the repository root with Python 3.10+ and only the standard library:

```sh
python -I -S -B experiments/shared/codex-461-rua-progress-sufficiency/probe461.py
```

[The reader](probe461.py) rebuilds the verified 402 archive unless its path is passed as a positional argument. It reconstructs the source handbacks, registered text and ordered image hashes, checks the release and 96 replies and joins the original responses. Expected canonical SHA-256: `e8f49042b49fcd4ed226bf95d168259c11cf515164f30a92da564b307ce38315`. It does not run inference, fetch imagery or perform simulation. RGB bytes and raw model packets are not in the public release; this is a check on recorded evidence, not new inference.

## Score a different supervisor

```sh
python -B -I -S scripts/vla_diag_rua.py example forecast --text
python -B -I -S scripts/vla_diag_rua.py forecast-score --ledger answers.json --actor ACTOR_SHA256 --seal ANSWERS_SHA256 --text
```

The first command fully reproduces the recorded example. The second requires a **new** independently registered actor and its own **128** replies, not the 96-row archive. Replace both placeholders with lowercase hexadecimal SHA-256 values. Optional `--pairs-zip` uses a verified 402 archive; `--out new.json` writes the complete per-point report without overwriting. Neither command imports participant code, issues a request, calls a simulator or feeds a policy. `forecast` is not a `freeze` or `run` panel.

1. A trusted organizer first pins the policy identity, preprocessing, decoder, data access and question order independently of the ledger. Use `sys.path.insert(0, 'scripts')`, `import vla_diag_rua as api`, then `api.forecast_reader().question_set(path_to_verified_pairs_zip)` with a `pathlib.Path`. This gives a deterministic 128-entry mapping of header hash to `text` and ordered `images` hashes. It does not export sensor bytes. Only organizers with the authorized, matching RGBs can measure new participants. Check the three raw frame hashes and order. Deliver **only** the text and the three images to an isolated stateless worker per question. Do not expose keys, lookup rows, identities of conditions, expected responses or historical actions. Protect against repeat issue outside this offline reader.
2. The organizer records each `feedback` Boolean once under the original header. The JSON ledger must contain exactly `plan` (`34aa6d2571aa7477c31a69aabd1bedb923e329262ffdcc842a49b510af9200fc`), `actor` (the independently committed identity), and `answers` (the 128 header keys mapped to JSON `true` or `false`). Duplicate keys, integers, missing or foreign questions, extra fields and the archived actor identity are rejected. The seal is fixed externally before scoring: SHA-256 of `json.dumps(doc,sort_keys=True,separators=(',',':'),ensure_ascii=True,allow_nan=False).encode('ascii')` without a newline. The reader checks consistency, not authenticity or blinding. Public labels make this a development probe.
3. [The reader](feedback461.py) reconstructs all questions, recomputes each mapped action and candidate outcome, and checks these counts a second way with sets. No historical answers or timing measurements are attributed to the participant. For a synthetic input check without images use `python -I -S -B -m unittest discover -s experiments/shared/codex-461-rua-progress-sufficiency -p "test*.py"`. Constant or artificial answers in these tests are **not** scores for any model.
