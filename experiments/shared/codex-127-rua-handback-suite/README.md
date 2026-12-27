# RUA Hand-back 136

One stateless selector, one RGB/text stream, one diagnostic card. This is a
public development test at **six supplied physical states**, not 136 autonomous
rollouts, a hidden exam or a leaderboard. No generated programs are executed.
[Protocol](../2026-12-27-codex-127-rua-handback-suite.md) · [Evaluator CLI](../../../scripts/vla_diag_rua_selector.py) · [Reference and controls](card.json)

## 1. Check the installation

From the repository root, Python 3.10+ with NumPy and Pillow. No assets,
model, GPU, API key or network needed for these two commands:

```sh
python scripts/vla_diag_rua_selector.py self-check
python experiments/shared/codex-127-rua-handback-suite/audit127.py
```

The first command always answers A. The second verifies the source ledgers
and builds the same report from archived model choices. It does not request
new answers or check the raw simulator state again.

## 2. Plug in a stateless selector

Rebuild the [six physical handovers](../codex-122-rua-rebuild-interface/README.md#rebuild-from-an-empty-output-directory)
once. `OUT` below is the directory produced by that procedure. Exact sensor
and command checks are required. If you already have those six packets, skip
the simulator step. Use new output filenames; existing files are not replaced.

```sh
CLI=scripts/vla_diag_rua_selector.py
DEMO=experiments/shared/codex-122-rua-rebuild-interface/agent122.py
python "$CLI" export "$OUT/packets" "$OUT/questions.jsonl"
python -I "$DEMO" first "$OUT/questions.jsonl" "$OUT/answers.jsonl"
python "$CLI" score "$OUT/answers.jsonl" "$OUT/results.json"
```

Replace the middle command with your worker. Give it **only** the question
stream, not the scorer, digests, original packets or results. Each UTF-8 JSON
line contains `text` and `rgb` (base64, consecutive front and wrist 256×256×3
uint8 images). Decode as in the [example](../codex-122-rua-rebuild-interface/agent122.py).
Answer each independently. Do not use row order, lookups or memory of other
questions. Python `-I` is not a sandbox. Isolate untrusted workers separately.

Return one JSON line with `question` (lowercase SHA-256 of the exact question
bytes without line ending) and `answer` (`A` or `B`). Any other string after
trimming is `INVALID`. Missing/foreign/repeated questions or malformed rows
reject the submission. Answer order does not matter. The card contains no
input images. Store the images and model responses privately. The fixed-A
[round trip](roundtrip.json) checks the stream, returned answers and card.

## 3. Read the card

| Field | Unique inputs | What to check |
|---|---:|---|
| `explicit` | 24 | Follow a [new instruction](../codex-122-rua-rebuild-interface/README.md) under both action orders. A text-only rule can pass. |
| `vision.visual` | 24 | Same text, [opposite landing sites](../codex-123-rua-visual-switch/README.md); then the same images with different requests and button assignments. |
| `vision.receiver` | 12 | Predict the landing site without choosing a motion. |
| `vision.blank_unique` | 4 | Four distinct grey controls. Reusing each for six aligned comparisons adds no requests. |
| `history` | 72 | Change only the [displayed historical request](../codex-126-rua-command-history/README.md) or only the image pair. |

The eight privileged previews from 123 are excluded entirely. There is no
single total score. Invalid responses remain in unconditional denominators;
`null` denotes no valid opportunity where the metric is conditional.

### Why an extra crossed check?

A controller can ignore the scene, always keep holding the package and still
be correct under **both** the true and wrong logs in 12/24 cases. For each
layout/package pair, requested receiver and button order, `visible_cross.four`
requires all four choices correct across two image pairs × two displayed
commands. `visible_cross.eight` additionally requires the reversed A/B order.
The hidden-log questions remain separate. These are overlapping group checks
of the same answers, not new trials. They were designed **after** examining
the old results. Passing cannot rule out other image shortcuts.

| Control or reconstructed selector | Four right | Also reverse the buttons |
|---|---:|---:|
| Always A | 0/12 | 0/6 |
| Always hold | 0/12 | 0/6 |
| Trust the requested destination in the log | 0/12 | 0/6 |
| Qwen3-VL-8B, archived answers | 0/12 | 0/6 |
| Verified landing, privileged ceiling only | 12/12 | 6/6 |

The 8B reconstruction reuses 24 decisions from 118 via the 122 public
projection, 40 non-privileged decisions from 123 and all 72 from 126. It
matches the original component scores. This is not a fresh end-to-end run or a
comparable runtime measurement. The state selection itself depends on an
8B agent reaching a correct grasp. Autonomous reachability and execution
must be measured [separately](../../../docs/vla_diag_rua_quickstart.md).
