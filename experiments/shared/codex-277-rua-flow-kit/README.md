# RUA-Flow: connect one worker, keep three denominators

[Registration](../2026-12-29-codex-277-rua-flow-kit.md) · [User guide / 中文接入](portable.md) · [Builder](bundle277.py) · [Template receipts](template-receipts.json.gz)

**Evaluate three different questions without summing their scores.** The
classifier in `example_worker.py` is deliberately simple: a template uses the
instruction and opening, ignores images and always declares `DONE`. It tests
communication, not learned capability.

| Panel | What the participant controls | What stays fixed | Template: references / distinct / additional |
|---|---|---|---:|
| [Self-routed](../codex-136-rua-interactive-tree/README.md) | Pickup through final report | Start, instruction, disturbance | 160 / 110 / 110 |
| [Clarification](../codex-275-rua-clarify-destination/README.md) | Ask, destination, recovery, report | Earlier 8B pickup, including mistakes | 400 / 210 / 210 |
| [Hand-back](../codex-276-rua-handback-header/README.md) | Reopen or delegate withdrawal | Measured pre-return history, two update contexts × three headings | 240 / 240 / 160 |

One isolated template process received **480 questions** for 800 references.
Eighty would have been repeated across panels if the programs had been run
separately (560 distinct-per-panel calls). That is a count of saved messages,
not a latency improvement. The worker received exactly one text and two raw
RGB views per question. The evaluator never sent an entire task description,
judge label or sibling branch. Do not cache decisions for a stateful planner.

The template reaches 32/32 strict on self-routed transfer and 20/32 after a
fixed pickup on those same requests. It gets 10/10 eligible hand-back pairs
right in all six presentations. Upstream pickup mistakes cannot be fixed by
choosing the right release. The 8 dev and 32 transfer requests share one scene
graph. No new robot motion or actual model calls were made for this packaging
check. The separate historical examples are a **2B self-routed** ledger and
an **8B fixed-upstream** ledger. They are not one score or head-to-head test.

## Build once with the full repository

Requires Python 3.10+ with NumPy and Pillow. Run at the root. The integration
reader checks saved wire receipts against each upstream scorer. The builder
uses a file allowlist and includes no raw images, model or host paths.

```sh
D=experiments/shared/codex-277-rua-flow-kit
python -B -I "$D/verify277.py"
python -B -I -m unittest discover -s "$D"
python -B -I "$D/bundle277.py" RUA-Flow-277-v1.zip
```

The two tested Python versions produced the same 12-file distribution:
266,301 bytes, SHA-256 `ce40b7459e8a22520ac13dc0a97d2122b3b8666ea551ccc213e6e6642f07140c`.
The graph pin `8560582caf11a642bb20f8e993d75776a835a2cc1329fae61ece051cde0aa334`
identifies 1,600 possible prompt/view combinations, **not** a sample size.

## Run after extracting (standard library only)

```sh
python -B -I -S flow277.py verify
```

For a new model use a [rebuilt, validated private sensor archive](../codex-139-rua-clean-rebuild/README.md),
then follow [the worker instructions](portable.md). Use new output paths.
Independent scoring needs just `answers.json` and the extracted kit. The
standalone recount verifies choice consistency and evaluates requested goals;
it cannot authenticate the sender, reproduce physics on another renderer,
measure real-time performance or guarantee isolation of untrusted code.
