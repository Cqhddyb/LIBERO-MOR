# Two-bin sorting: check the start before asking a policy to sort

[Registration](../2026-12-28-codex-224-atlas-two-bins.md) · [Compiler](../../../scripts/vla_diag_atlas_two_bins.py) · [Roster](plan.json) · [CPU](cpu.json.gz) · [Camera](egl.json.gz)

A wooden tray and a basket are both present. There is no plate. Both goals use `in`: the policy has to bind each of two objects to a different receiver. For instance, put the black bowl in the wooden tray and the porcelain mug in the basket, or reverse these assignments from the **same** physical start. In this bank only, `p` is the wooden tray and `r` the basket. Do not pass these IDs to a scorer that assumes a plate.

| Surface | Candidate graphs | Reset and sightline pass | Both camera branches match | Paired instructions admitted |
|---|---:|---:|---:|---:|
| Coffee table | 45 | 15 | 15 | 30 |
| Floor | 45 | 45 | 45 | 90 |

There are 60 reset-qualified graphs, 120 individual requests, and 90 different conjunctions of two native predicates. These are **not** 120 new task types. The same 15 object pairs (30 instructions) can be compared across both surfaces. The two surfaces are pre-existing, not new rooms. The smaller coffee-table panel is selected by geometric visibility. Never compare the unmatched aggregates as a surface effect. No policy was evaluated and physical completion has not been established by this gate.

## Recount and export the 60 pairs

Python 3.10+, NumPy and Pillow, from the repository root. No simulator, GPU, network or weights are needed. Use an unused output path.

```sh
D=experiments/shared/codex-224-atlas-two-bins
python "$D/plan224.py"
python "$D/audit224.py" cpu
python "$D/audit224.py" egl --out new-sorting-starts
python -m unittest discover -s "$D"
```

Each scene directory contains `admission.json` and two `episode.bddl` / `request.json` pairs in `ap-br/` and `ar-bp/`. The index digest is `e1aed5de638d612f3f1c1b925c9b73d7b9ec569744aadc0da48225b8087abdf0` (canonical JSON, excluding newline). Keep identifiers, BDDL, placements, goal predicates, seed and proof on the evaluator side. Only the instruction from these files may enter the policy, alongside permitted live observations. Require both reset traces, native and camera evidence before trusting an admission. A hash is not an image. Exports of the raw compiler include the rejected 30 graphs and are **not** an evaluation panel.

## Rebuild for a separately registered run

`plan224.py --native` re-parses all [180 generated tasks](native.json) with BDDL 1.0.1. For physical resets use the [187 asset list and camera setup](../codex-187-atlas-low-workspaces/README.md) and the [pinned numerics](../codex-031-atlas/reset.json). With CUDA visibility initially empty run `gate224.py --root NEW --workers 4` for the four CPU pilot pairs. After verification, use the same root with `--workers 8 --pilot-pin CPU_PILOT`. For cameras specify `--gpu ID --cpu-pin CPU_FULL` on a free, exclusive device, first for the lowest accepted index and then adding `--pilot-pin EGL_PILOT` to evaluate the remainder. Pins in [audit224.py](audit224.py) are canonical hashes for this exact run. Do not retry a pending episode, combine partial ledgers, or choose another seed on a failure.

The CPU gate compares the two goal assignments from reset through 30 neutral ticks. It checks stability, visibility, false initial targets, geometry, unintended contacts and direct support of all five objects through the last eleven observations. All 30 exclusions failed only visibility. For the other 60, the two 256² RGB views and front segmentation counts agree across assignments; state trajectories agree with CPU. The smallest front count over targets and receivers was 114 pixels. No raw images are distributed.
