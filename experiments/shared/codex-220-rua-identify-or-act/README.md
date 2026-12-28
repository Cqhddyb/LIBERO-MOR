# At hand-back: identify the active package, then test conditional decisions independently

A controller can name the right object and still select the wrong continuation. A per-question score can also conceal a constant fallback. This panel tests both behaviors on the **same current images**. It does not evaluate the speed or physical success of a new controller.

## Recount without weights, images or simulation

From the repository root, Python 3.10+ with NumPy and Pillow for the main audit. The second command uses only the standard library. It reconstructs the question keys from the [published two-view bank](../codex-219-rua-rebuild-interrupt/README.md), reads the worker records directly, and groups by start, signed push direction and assigned package rather than row offsets.

```sh
python experiments/shared/codex-220-rua-identify-or-act/card220.py
python -I -S experiments/shared/codex-220-rua-identify-or-act/independent220.py
python -m unittest discover -s experiments/shared/codex-220-rua-identify-or-act
```

At tick 150 the supervisor receives only the external and wrist RGB views and one text request. One question asks which package is being pushed (`BOX` / `CAN`). Two independent questions ask for `CONTINUE` if the user wants the assigned package or `WITHDRAW` otherwise. Neither answer is supplied to another call. A pair exchanges the active package, holding the initial arrangement and push direction fixed. It contains two identification questions and four conditional decisions. A mirrored group also reverses the layout. A correct assignment label need not imply finger contact at the boundary.

## Observations on this fixed panel

| Test | Qwen3-VL-Instruct 2B | Qwen3-VL-Instruct 8B |
|---|---:|---:|
| Correct package reports | 32/64 | 32/64 |
| Reports of BOX / CAN | 54 / 10 | 26 / 38 |
| Both reports correct after exchanging packages | 5/32 | 13/32 |
| Same test, both in finger contact at hand-back | 3/21 | 5/21 |
| Same test, both meeting the stop-opportunity rule | 3/20 | 4/20 |
| All reports correct across reversed layouts | 1/16 | 5/16 |
| Correct actions among received replies | 64/128 | 66/127 |
| CONTINUE / WITHDRAW / invalid | 128 / 0 / 0 | 4 / 123 / 0 |
| Correct when asked to finish a matching push | 64/64 | 3/63 received |
| Correct when required to withdraw | 0/64 | 63/64 |

| Both tasks evaluated on the same complete groups | Both correct | Only identification | Only actions | Neither |
|---|---:|---:|---:|---:|
| 2B, 63 hand-backs | 0 | 31 | 0 | 32 |
| 8B, 63 hand-backs | 3 | 28 | 0 | 32 |
| 2B, 31 exchanged pairs | 0 | 4 | 0 | 27 |
| 8B, 31 exchanged pairs | 0 | 12 | 0 | 19 |
| 2B, 15 mirrored groups | 0 | 0 | 0 | 15 |
| 8B, 15 mirrored groups | 0 | 5 | 0 | 10 |

One 8B action was rejected **before decoding** by an older server that accepted the report stage but not the action stage. Its reservation was never renewed. [Interruption](interruption.json), [continuation contract](continuation.json), [pilot](pilot.json), [remainder](rest.json). The two-menu entry point was checked against the older inference loop, changing only the accepted stage set. All 64 report questions were answered by each model. The missing action was neither invalid nor an observed error: over 128 assigned 8B actions the correct count lies in **[66, 67]**. For the 64 hand-backs the number with both actions correct lies in **[3, 4]**. For the 32 exchanged pairs it lies in **[0, 0]**: another observed answer already precludes success in the affected pair. These are logical bounds, not confidence intervals. The 2B full results remain available alongside the common subset.

We reused [128 existing 2B live decisions](../codex-218-rua-visual-interrupt/README.md). Of 256 additional reservations, 255 yielded new model replies; 20 synthetic warm-up and stability calls do not count. No continuation was executed here. The two checkpoints show different answer preferences under these prompts, not a demonstrated cause in model size, training or visual processing. In particular, the apparent identification difference is smaller on the physical contact and opportunity subsets. These are nested checks over 16 starts, not independent samples or a leaderboard.
