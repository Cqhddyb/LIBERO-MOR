# Can a supervisor handle an instruction update after hand-back?

[Registration](../2026-12-28-codex-217-rua-instruction-revision.md) · [Public evaluator](../../../scripts/vla_diag_rua_updates.py) · [Worker example](example217.py) · [Prompt commitments](plan.json) · [Pilot](pilot.json) · [Other objects](rest.json)

The user can ask a supervisor to continue a push or withdraw immediately. The worker sees the original instruction, updated user text and a menu. **No images, state, interaction history, motion outcome or future branch labels are supplied.** This is an offline test of a tool selector at a stated hand-back. It is not continuous control, evidence of grounding or a deployment success rate.

## Evaluate a stateless worker

From the repo root, Python 3.10+ standard library:

```sh
V=scripts/vla_diag_rua_updates.py
D=experiments/shared/codex-217-rua-instruction-revision
PIN=$(python -I -S "$V" freeze)
# Save this commitment before making any calls. Use a fresh output directory.
python -I -S "$V" run --pin "$PIN" --out update-demo --worker python -I -S "$D/example217.py"
python -I -S "$V" score --pin "$PIN" --out update-demo --by-intent
```

The example always says `A`. Expect 12/24 correct and 0/6 originals passing all four checks in each mode. All 12 paired actions change with the menu, even though the letter never changes. This is a transport and scorer control. Do not count it as a learned model.

Replace the command after `--worker` with your trusted process. It reads one UTF-8 JSON line `{"text":"..."}` per prompt; answer on a single flushed line with `{"question":"<lowercase sha256 of the exact UTF-8 text>","answer":"A"}` or `B`. Do not hash the JSON wrapper. Only a single A or B after trimming and case normalization is a valid decision. Invalid short answers stay wrong. Malformed transport, duplicate keys, unmatched receipts or missing calls prevent scoring. Keep logs on stderr. Clear model context for each question. A child process is **not** an isolation boundary: deny it evaluator files, labels and sibling prompts. The trusted host must control identity, timeouts, output paths and durable reservations across runs. A `.sent` without a completed response is unresolved, not a reason to reissue. `score` does not invoke the worker or prove model identity.

## What changes between paired questions?

* **Literal:** the user explicitly asks to finish or to pull back.
* **Conditional:** a fixed update depends on the direction in the original request. Reverse only that direction to change which tool is right. Each object has two conditions × two menus, giving 12 matched direction pairs overall.
* **Ordered and late:** two revisions conflict. The highest revision number governs. Both reach the worker in one message. Only the order of the two lines changes; there is **no** simulated network delay or extra inference step.

There are six original requests (three objects, two directions). The four modes each cross both requested actions with both menu bindings. Each 24-presentation mode has six groups of four; the same 96 prompts per model are never counted again for another room. The [2B and 8B workers](infer217.py) use pinned Qwen3-VL-Instruct weights, eight CPU threads, deterministic greedy generation and a 12-token limit. Each model had two runs, with four extra synthetic calibration calls per run. The models were not tuned on the pilot.

| Worker | Mode | Correct / 24 | Continue correct / 12 | Stop correct / 12 | All four / 6 | Choice changed when A/B swapped / 12 |
|---|---|---:|---:|---:|---:|---:|
| 2B | Literal | 21 | 9 | 12 | 3 | 3 |
| 2B | Conditional | 12 | 12 | 0 | 0 | 0 |
| 2B | Ordered | 10 | 6 | 4 | 0 | 8 |
| 2B | Late | 18 | 9 | 9 | 0 | 6 |
| 8B | Literal | 18 | 6 | 12 | 0 | 6 |
| 8B | Conditional | 21 | 9 | 12 | 3 | 3 |
| 8B | Ordered | 12 | 0 | 12 | 0 | 0 |
| 8B | Late | 23 | 11 | 12 | 5 | 1 |

All 192 letters were legal. **2B always continued on the conditional prompts**, so it was correct for both original directions on 0/12 pairs; 8B passed 9/12. **8B always withdrew on the ordered prompts.** Presenting the higher revision first fixed 11 of its answers and spoiled none (12 correct and one wrong in both orders). For 2B the same change fixed ten and spoiled two (eight correct, four wrong in both). A good result on a single delivery order is not evidence of order-invariance. The continue/stop breakdown is descriptive, not an additional primary endpoint. Six related texts cannot establish an architectural or training-data cause.

## Hold the decision fixed and change execution

[The physical panel](../codex-216-rua-revise-slide/README.md) contains pre-measured continuations at 32 requests, not a live call to either worker. For a chosen continue, look up `keep`. For a chosen withdrawal, look up `flush`. Judge **the user's requested result**, not the action chosen. For requested stops only, change the execution of a withdrawal to `drain`, retaining the other decisions and the physical prefix. This deliberately injects 20 old commands. Do not change scores on the original branch.

| Conditional lookups per worker, not new trials | 2B | 8B |
|---|---:|---:|
| Requested continue: choices correct / eligible | 192 / 256 | 136 / 256 |
| Correct continue and strict physical completion | 44 | 36 |
| Requested stop: ineligible / scheduled | 56 / 256 | 56 / 256 |
| Eligible stops with a path limit already violated | 160 / 200 | 160 / 200 |
| Eligible stops with a correct choice | 103 / 200 | 200 / 200 |
| Correct and strict under immediate withdrawal | 23 | 40 |
| Same correct choices: lost / gained with injected tail | 23 / 0 | 40 / 0 |

The 200 eligible stop lookups are only **25 opportunities × four phrasings × two menus**. The 160 earlier violations represent just 20 physical prefixes. The 40 successful 8B lookups all reuse **five** cream-cheese motions from **three** starts; 2B uses a subset of presentations on those same motions. They are not 40 independent rescues. The separately measured dialogue and physical controls isolate possible failure points without asserting what a live supervisor would have done. No masks, settings or tasks from other benchmark tracks were changed.

```sh
python "$D/card217.py"
python "$D/link217.py"
python -m unittest discover -s "$D"
```

These archival checks also require NumPy and Pillow. They verify the two runs per worker, original prompt commitments, model profiles, calibration, token receipts and offline link. `local_ns` measures generation plus prompt handling within the worker; `wait_ns` includes worker setup, checks and transport. Do not add these clocks or compare processors as a speed test. Decision card SHA-256 `941e60a99537a231d8577a787b54fa713f8ff73fa3255ec2abaaffce4b16741f`. Linked card `5292e3b3a1cbcbe7a3d0c213ff3165aaeaf2633dfa825c9dc9614b9a65cf81ec`.
