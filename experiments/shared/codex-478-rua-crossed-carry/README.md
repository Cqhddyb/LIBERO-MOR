# 478 · Does a change of control authority change the carry?

This is a planned paired instrument check with **one** fitted controller, not a comparison between two foundation models. A different placement of the same items calls for a different motion. The controller uses only the first front RGB and a fixed instruction grammar. The upper and skill receive the same allowed sensor channels, but do not use privileged poses, wrist pixels or proprioception to select the head.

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
