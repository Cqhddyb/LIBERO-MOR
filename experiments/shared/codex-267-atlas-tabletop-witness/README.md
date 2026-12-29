# Can the robot sort the same two objects in both directions?

[Registration](../2026-12-29-codex-267-atlas-tabletop-witness.md) · [Reset screening](../codex-264-atlas-tabletop-sorting/README.md) · [Plan](plan.json.gz) · [Summary](card.json) · [What is actually measured by policies?](../codex-262-atlas-placement-inventory/README.md)

**164 of 175 physically admitted starts have a robot demonstration in both directions.** Keeping all 339 successful directions would give one destination assignment an advantage on 11 starts. The paired subset contains 328 directions covering all 90 existing meanings. This is not a release of 328 new policy trials. Camera verification is separate; the future matched set must pass both screens at the same starts.

| Surface | Attempted starts | Demonstrated directions | Both assignments | Only one | Neither |
|---|---:|---:|---:|---:|---:|
| Main | 45 | 90/90 | 45 | 0 | 0 |
| Kitchen | 45 | 90/90 | 45 | 0 | 0 |
| Living | 40 | 74/80 | 34 | 6 | 0 |
| Study | 45 | 85/90 | 40 | 5 | 0 |

Each start comes from the two-branch CPU reset screen. Five previously excluded living-room graphs are not restored. The reference controller uses privileged geometry and moves A, then B, in two 280-tick segments. At 20 Hz the total simulated motion is 28 seconds per direction. Independent processes replayed all 196,000 commands. Both objects had a confirmed grip, lift and carry on all 350 directions. The final ten ticks also need both requested placements with direct support, no reversed placement and no monitored finger contact. A missing demonstration is **not** proof the task has no solution. These controls do not expose state to a policy or force tested policies to follow a particular order.

- A to the wooden tray, B to the basket: 168/175 witnessed. Exchanging destinations: 171/175. All 339 joint strict successes had a 20-tick follow-up and passed it; none later failed at the end. The other 11 never achieved joint strict. The first four starts (eight controls) are included once.
- **Post hoc:** of the 11 misses, six lacked A's supported goal in the final window and five lacked B's. This locates the missing condition; it does not identify the reason for it.
- Of 58 meanings previously evaluated on only one lower surface, 52 have paired demonstrations on four more surfaces, four on three, and two on two. This does not change the number of measured policy surfaces. Four more demonstrations per meaning are not four more task meanings.

## Why a bystander displacement check matters

The strict endpoint and low-impact criterion answer different questions. The former requires a clean release, the latter checks the full episode for displacement and direct robot contact with a bystander while allowing some other contacts. They are **not nested success thresholds**. In a [post hoc recount](impacts267.py), four controls exceeded the bystander limits despite zero recorded direct robot contact ticks with the bystander; three still passed strict. In control 108 the mug moved up to 118.50 mm and tilted 84.17 degrees. These are maxima relative to handover, not a final pose or proof of a particular collision mechanism.

| Strict endpoint | Low-impact pass | Low-impact fail |
|---|---:|---:|
| Yes | 336 | 3 |
| No | 0 | 11 |

Keep both measures. Do not add a retrospective gate to the original 164 pairs or count `other_run3 = false` as proof of no disturbance.

## Recount the evidence

From a checkout, Python 3.10+. The first two commands use only the standard library. The independent reader binds task and reset identities and derives labels from the published event streams. It cannot recreate private motion files or remeasure lift distances. The third and fourth commands also need NumPy and Pillow.

```sh
D=experiments/shared/codex-267-atlas-tabletop-witness
python -B -I -S "$D/independent267.py" full
python -B -I -S "$D/impacts267.py"
python -B -I "$D/card267.py"
python -B -I -m unittest discover -s "$D"
```

For a separately registered reproduction on the [same CPU stack and assets](../codex-264-atlas-tabletop-sorting/README.md), use a fresh root, no visible GPUs and one thread per process. Run `run267.py --root NEW --workers 4`, verify the eight original pilot receipts, then use the same root with `--pilot-pin DIGEST` to run only the remainder. All pins use canonical JSON without its final newline. Do not reuse or resume uncertain tickets. No renderer or model checkpoint is needed.
