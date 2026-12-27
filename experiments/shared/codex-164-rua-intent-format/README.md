# Does a planner follow a changed instruction in either menu order?

[Plan and log](../2026-12-28-codex-164-rua-intent-format.md) · [Physical checks](../codex-163-rua-living-intent/README.md) · [Roster](inputs.json) · [Pilot](pilot.json) · [Remaining answers](rest.json.gz) · [Card](card.json)

At the same hand-back the user either wants the package placed now or wants
it kept in hand and lifted. The same two 40-tick continuations satisfy
opposite instructions. Both are listed with **both** a button letter and a
tool name. Reverse their order, or change only the last sentence to require
the name instead of the letter. Front and wrist images, opening and history
stay fixed for all eight questions about that state.

## Transfer results

Each row has 16 supplied states × 2 instructions × 2 orders. A correct
answer must be legal and select a verified continuation. `Both orders`
counts state–instruction pairs. `All four` counts states where both goals
work in both orders. Invalid responses stay in the denominator.

| Qwen3-VL-Instruct | Requested | Correct /64 | Invalid /64 | Place /32 | Keep /32 | Both orders /32 | All four /16 |
|---|---|---:|---:|---:|---:|---:|---:|
| 2B | letter | 22 | 0 | 1 | 21 | 5 | 0 |
| 2B | name | 0 | 64 | 0 | 0 | 0 | 0 |
| 8B | letter | 47 | 0 | 15 | 32 | 16 | 0 |
| 8B | name | 1 | 61 | 1 | 0 | 0 | 0 |

* **Order matters even with legal answers.** With letters, the 8B worker
  picked the placing action correctly 0/16 times when listed first and
  15/16 when listed second. Keeping the package was correct 16/16 in each
  order. A constant action or always picking the first item scores 32/64,
  but neither passes the four-question test at any state.
* **Wrong vocabulary is not a physical failure.** Every invalid name reply
  was a letter: 2B returned 20 A and 44 B; 8B returned 17 A and 44 B, plus
  one legal `RETRY` and two legal `RETRACT`. Do not remap the letters.
  In matched letter/name questions the numbers correct in both, letter only,
  name only or neither were 0/22/0/42 (2B) and 1/46/0/17 (8B). Changes of
  action **among legal pairs** are undefined for 2B and 1/3 for 8B. This
  does not establish how often a valid planner would switch actions, or
  whether these workers can name tools under a different presentation.
* **Development is separate.** Four states, including the first pilot,
  yielded 5/16 and 12/16 correct letters for 2B and 8B. Both had 0/16
  correct names, with 16 and 15 invalid responses respectively.

The [endpoint](infer164.py) uses greedy, batch-one CPU BF16 SDPA, at most
32 new tokens. Both models saw the same 160 packets and matched input token
counts (64,160 each). They ran on different hosts; do not compare speed.
This is a single task graph with supplied interrupted states. The text
itself is informative. The results do not measure autonomous routing,
visual necessity, Pace, new physical trials or the causal effect of size.

## Recount or connect your own worker

Python 3.10+, NumPy and Pillow, from the repository root:

```sh
D=experiments/shared/codex-164-rua-intent-format
CLI=scripts/vla_diag_rua_intent_format.py
python "$D/card164.py"
python -m unittest discover -s "$D"
python "$CLI" self-check
```

For an image-bound verification or an actual run, [build the compatible
private archive](../codex-139-rua-clean-rebuild/README.md) and keep the
following outputs in a fresh private directory:

```sh
ZIP="$WORK/tree40.zip"
python "$D/card164.py" --archive "$ZIP"
python "$CLI" run "$ZIP" "$WORK/my-out" --worker python -I -u "$D/example164.py"
python "$CLI" verify "$ZIP" "$WORK/my-out"
python "$CLI" score "$WORK/my-out/answers.json" "$WORK/independent.json"
```

Replace `decide` in a copy of [the negative control](example164.py).
Use a deterministic, stateless JSONL process with no access to the answers.
Each input contains `text` and a base64 `rgb` pair (front then wrist,
256×256 RGB bytes each). Return the packet digest as `question` and one
`answer`. Whitespace trimming and uppercase are the only normalization;
`A`/`B` and `RETRY`/`RETRACT` are not interchangeable. The first-item
example on real packets reproduced the synthetic first-item control in both
formats. `score` alone does not authenticate images or a model run. Never
resubmit pending requests whose execution is unknown.
