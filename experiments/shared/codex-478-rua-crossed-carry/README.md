# 478 · Does a change of control authority change the carry?

This is a paired instrument check with **one** fitted controller, not a comparison between two foundation models. A different placement of the same items calls for a different motion. The controller uses only the first front RGB and a fixed instruction grammar. The upper and skill receive the same allowed sensor channels, but do not use privileged poses, wrist pixels or proprioception to select the head.

| Inventory (plus popcorn) | Development surfaces | Evaluation surface |
|---|---|---|
| Butter, chocolate pudding | Living, study | Kitchen |
| Cream cheese, macaroni and cheese | Kitchen, study | Living |

Both slot orders are present. All eight named meanings are in development. It is the pairing of a work surface and an inventory that is new to these two fitted components. No claim about pretraining exposure or unseen rooms follows. The visual training frames and motor demonstrations have separate seeds. The test scenes already have published feasibility witnesses; they are not secret holdouts.

1. [Freeze](training.json) two visual centroids per inventory and 16 movement heads by specifying their development sources before accessing them. The [fit](fit478.py) averages two demonstrations per head, keeping each of 280 seven-dimensional samples. No test action tapes enter training.
2. [Direct](direct478.py) sends all 28 blocks. [Hybrid](hybrid478.py) delegates one block at a time for 14 blocks, then writes the remaining 14 directly. Both actors independently infer the same slot from the first image. Actual grasp status at hand-back is measured, not assumed.
3. [Compare](parity478.py) all input and action-block commitments, replay-backed states, contacts and both judges. Only complete quartets are eligible. The clock is lockstep; readings, renders, grants, switches and loaded switches have different denominators.

Read-only source checks, from repository root (Python 3.10+, tests also need NumPy):

```sh
python -B -I -S experiments/shared/codex-478-rua-crossed-carry/fit478.py
python -B -I experiments/shared/codex-478-rua-crossed-carry/test478.py
```

Expected training plan digest: `61d58170eed02130cd87c6664d9b61829577bceac12e55c02decf0d91163d830`. These checks use synthetic inputs and public commitments, not new simulation or policy trials. Consult the [append-only registration](../2027-01-02-codex-478-rua-crossed-carry.md) for execution status.

## Final paired results

```sh
python -B -I -S scripts/vla_diag_rua.py example crossed-carry --text
python -B -I -S experiments/shared/codex-478-rua-crossed-carry/read478.py --through rest --expect 73ea4d6bcf14912183a09f8237cb6b8cb41974148fe023aef9f972b0f8d39781 --text
```

The [full summary](rest.summary.json) includes the pilot **once**. Starts 5 and 10 ran Hybrid first. Across both orders all 16 matched pairs used different writers for the first 14 blocks, yet all 448 pairs of input packets, seven-channel blocks, state and contact commitments matched. The physical runs total 32 and each has an independent replay. There are 16 paired requests, four layouts, eight named goals and one fitted controller.

| Counts or total seconds over 16 runs | Direct | Hybrid |
|---|---:|---:|
| RGB requests / captures / cache hits | 896 / 896 / 0 | 1,344 / 896 / 448 |
| Expirations / switches to Direct / loaded switches | 0 / 0 / 0 | 224 / 16 / 0 |
| Simulated seconds | 224 | 224 |
| Control wall seconds | 104.458 | 103.418 |
| Time inside policy calls (included in wall) | 0.871 | 1.262 |
| Camera time (included in wall) | 21.630 | 22.146 |
| Separate verification replay time | 81.552 | 79.530 |
| Nominal final region / strict / tolerant | 12 / 0 / 0 | 12 / 0 / 0 |

**What failed?** The controller chose the right layout in 4/4 cases. Neither path sustained a bilateral grasp on the requested object for three ticks in any trial. Because nothing was held at takeover, loss after a loaded switch is **not applicable**, not 0%. A nominal pass requires only the final region condition over 20 ticks. It is not proof that the intermediate carry happened. This comparison does not isolate a training effect, certify an architecture, measure a free-running deadline or establish a speed advantage. It cannot be used as a leaderboard score for a new foundation model.

## Recount the paired delivery test

Run these checks at repository root with Python 3.10+ and the standard library. They load **receipts**, not model weights or movies. They never execute a policy or repeat physics. Keep the independent summary digest from the registration.

```sh
python -B -I -S experiments/shared/codex-478-rua-crossed-carry/read478.py --through pilot --expect 533c3743179d7f5f58de552cf8c7850f85e796d4d6db72ea76295bc47602933a --text
```

[read478.py](read478.py) rebuilds the phase order, fit commitments, both plans and their proofs. It calls the two process judges and cross-checks with the [public matched-delivery comparator](../codex-479-rua-matched-delivery/README.md). Remove `--text` for JSON by start. `layout_correct` refers to a single visual slot choice per start, not four independent classifications. `completed` compares the executed path with all four goals: entries are in A toward, A away, B toward, B away order. An integer gives the unique strict goal satisfied, starting at 0. A null means none. A different goal does **not** earn credit on the requested task.

Use the [public participant entry](../codex-477-rua-carry-entry/README.md) to test a new policy. For an interface check, keep the controller, initial state, control horizon and inputs fixed and change the delegation path only. Preserve each plan, pin, evidence file and seal separately. Compare them with `scripts/vla_diag_rua.py compare` rather than subtracting two independently averaged success rates. Matching delivery does not imply the policy solves the task. An unmatched pair calls for diagnosis, not deletion.

### Pilot: Direct first

All eight comparisons at starts 4 and 11 have a different writer but identical observation packets, delivered blocks, object states, contact records and grades. Of 112 Hybrid grants ending, only eight led to Direct writes, none holding the target. The additional 224 RGB requests were cache hits, not extra renders. The visual router picked the intended slot at both starts. A terminal-only check accepts 6/8 requests per route although none met the three-tick bilateral grasp criterion. Strict and tolerant success were 0/8 each. A transfer during this clock interval is **not evidence of a loaded hand-back**.

A supervisor exited after closing Direct and before issuing any Hybrid work. The original Direct records were preserved. All 41 Hybrid identifiers were independently verified unused and only that route was issued under a separate permit. See [registration](../2027-01-02-codex-478-rua-crossed-carry.md) and [pilot summary](pilot.summary.json).
