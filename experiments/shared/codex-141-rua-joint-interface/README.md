# One RUA submission, two different questions

[Registration](../2026-12-27-codex-141-rua-joint-interface.md) · [Evaluator CLI](../../../scripts/vla_diag_rua_joint.py) · [Example worker](example141.py)

**Can the planner get there? What would it do if it got there?** First let
one stateless worker pick a package, respond to a destination update, handle
a normal or interrupted release, and declare success or failure. Then give
it the correct route and ask only about recovery, with intact or missing
sensor information. An identical visible question gets exactly one answer.
The two cards are never averaged.

| Archived choices, transfer only | Correct route | Routed strict, normal / blocked | Routed appropriate / eligible | Supplied appropriate / eligible | Supplied blocked strict, intact → missing |
|---|---:|---:|---:|---:|---:|
| 2B | 24/32 | 12/16 · 0/16 | 0/12 | 0/16 | 0/16 → 0/16 |
| 8B | 20/32 | 10/16 · 5/16 | 5/10 | 9/16 | 9/16 → 16/16 |

The 8B worker with the aperture hidden retries on **all** 32 transfer sides,
including every empty hand. Pair selectivity falls to 0/16 even though every
blocked branch passes. This is a measured trade-off under a specific prompt,
not a general cost of retrying. Compare [routed decisions](../codex-137-rua-tree-real-worker/README.md)
and [supplied observations](../codex-138-rua-missing-aperture/README.md)
separately. Four transfer layouts from one graph are not independent rooms.
The agent never controls arbitrary motors here: the benchmark follows measured
branches of a fixed skill menu. No fresh policy execution or Pace score is
inferred from a published answer sequence.

## Try it

Use Python 3.10+, NumPy and Pillow at repository root. Without any assets:

```sh
CLI=scripts/vla_diag_rua_joint.py
D=experiments/shared/codex-141-rua-joint-interface
python "$CLI" self-check
python "$D/check141.py" 2b
python "$D/check141.py" 8b
python -m unittest discover -s "$D"
```

`self-check` deliberately abstains. The next two commands join public answers
and require byte-identical original subcards. For a real external worker,
[make a private tree40.zip](../codex-139-rua-clean-rebuild/README.md) once.
Set `ZIP` to that file (e.g. `ZIP="$WORK/tree40.zip"`). Use new result paths.

```sh
python "$CLI" run "$ZIP" my-result --worker python -I -u "$D/example141.py"
python "$CLI" verify my-result --archive "$ZIP"
python "$CLI" score my-result/answers.json independent.json
```

Replace everything after `--worker` with trusted argv for your worker. Adapt
`decide(text,front,wrist)` in the example. The text-only example abstains
when the opening is missing and on final declarations; a bad declaration does
not undo a physical success. The [JSONL wire format](../codex-136-rua-interactive-tree/README.md)
adds no task IDs, scores, reference choices or requested-fault labels.
Images are front then wrist. A missing numeric field appears as `unavailable`.
Normalization is trim and uppercase; a short out-of-menu answer is `INVALID`.
Malformed, unbound, extra or missing replies stop the run. `--timeout` is a
transport guard only. Do not resume incomplete directories or retry unknown
calls. Use a separate sandbox for untrusted code: this CLI and `python -I`
are not sandboxes. Keep the archive, references, clock, file system and other
sessions inaccessible to the planner. Do not use call order or cross-call state.

## Interpret files

- `answers.json`: one canonical choice per distinct visible packet. Its two
  projections, `routed.json` and `supplied.json`, also work with the original
  Tree-40 `score` and `card138.py --score` commands. Keys are not model inputs.
- `card.json`: `routed` is sequential, `supplied` fixes correct prefixes.
  `appropriate_both` requires leaving an empty gripper alone and opening the
  still-loaded one. Unavailable outcomes are not observations of failure.
- `receipts/` and `finished.json`: local waits and transport binding. `verify`
  checks both projections, completion and order; `--archive` also verifies raw
  packets. `score` does not attest the model, its isolation or elapsed time.

## Transport checks, not new agents

| Fixture | References | Routed inputs | Supplied inputs | Shared | Total distinct |
|---|---:|---:|---:|---:|---:|
| [2B answers](2b.json) | 280 | 110 | 88 | 30 | 168 |
| [8B answers](8b.json) | 280 | 110 | 88 | 28 | 170 |
| [Example rule](demo.json) | 280 | 110 | 88 | 40 | 158 |

We ran each interface on the independently rebuilt camera bank, then rescored
with the joint CLI and both original programs. The two archived round trips
use a test double preloaded with known responses. Never submit `echo141.py`
as a planner. Question intersections depend on the route. Deduplication
applies within a single deterministic worker session, not across models.
