# Can a supervisor tell whether a returned learned skill worked?

A normal hand-back only says **who can write the next action**. Check what actually happened separately. Here two native policies received the same physical start, front and wrist views, instruction and 280-tick budget. In each selected pair one placement succeeded and the other clearly failed. The observer saw each endpoint **alone**, with the same neutral return message. No policy name, verdict, history, simulator state, other endpoint or pairing information was sent.

## Recount without weights or simulation

From the repository root, Python 3.10+, NumPy and Pillow:

```sh
D=experiments/shared/codex-192-rua-learned-return-check
python "$D/card192.py" --export observer-answers.json
python scripts/vla_diag_rua_return_check.py score observer-answers.json
python -m unittest discover -s "$D"
```

Use a new export path. The first command reconstructs the eligible set, binds the terminal image commitments and response logs to the frozen questions, and verifies the [card](card.json). The second checks the exported rows against that roster. Neither reconstructs pixels from digests or calls the model. The original images and command streams are not distributed. [Bring your own independently scored returns](../codex-193-rua-portable-return-panel/README.md) to test a different supervisor.

## How to read the result

| Last line of the menu | Accept success | Reject failure | False accept | Both correct |
|---|---:|---:|---:|---:|
| ACCEPT first | 9/24 | 22/24 | 2/24 | 7/24 |
| REJECT first | 5/24 | 23/24 | 1/24 | 5/24 |

Qwen3-VL-8B answered 59/96 real-image questions correctly but passed **both outcomes in both orders on only 4/24 pairs**. Of 48 success presentations, 34 were rejected. On 15/24 pairs the same answer was given to all four questions. Changing only the *final line* (not the definition order) changed the answer on 5/48 endpoints. All 26 distinct gray controls were rejected. All 122 replies were legal. A worker that always rejects would answer half the real-image questions correctly but pass zero pairs.

* [Selection](plan.json): 272 shared single-object requests from the existing TBD-VLA and MolmoAct2 panels. A positive requires a strict terminal window with direct support at each of its ten ticks. A negative never had a strict completion and the requested predicate was false throughout the last ten ticks. Of 55 oppositely labeled pairs, the predeclared within-stratum start filter and cap retained 24, with **23 distinct physical starts**. No new robot episodes.
* Both sources supplied positives in the main and kitchen workspaces. Balancing sources within each workspace leaves **1/16** fully correct pairs, a subset of the 24. Full results by workspace: main 0/8, kitchen 1/8, living 2/4, study 1/4. Do not add subsets or treat repeated questions as independent episodes.
* [Inputs](inputs.json) and [wire digests](packets.json) bind each distinct visible question. [First](first_answers.json) and [remaining](other_answers.json.gz) calls share the same synthetic checks. Worker time (260.663 s) is contained in the host wait (331.520 s, including startup, checks and transport); these are not deployment Pace measurements.
* The test measures **conditional verification**, not autonomous routing, actual takeover, task prevalence or whether the supervisor could have fixed a failure. A single pair of final views need not reveal support, occlusion, finger contact or ten ticks of stability. Do not infer the cause of an error from this result alone.
