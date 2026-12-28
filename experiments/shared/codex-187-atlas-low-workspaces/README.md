# Two low workspaces: which starts can be compared?

[Protocol and log](../2026-12-28-codex-187-atlas-low-workspaces.md) · [Compiler](../../../scripts/vla_diag_atlas_low.py) · [Roster](plan.json) · [CPU receipts](cpu.json.gz) · [EGL receipts](egl.json.gz) · [Summary](card.json)

The generator uses two different support surfaces, robot base poses and front cameras. It pairs the same objects and receptacles with both. These are separate from the original Atlas registry and Core. **This panel checks the start, not the ability to finish.** A successful reset is not a policy trial, and the 210 goal semantics are not new.

| Layout 0 | Attempted starts | CPU accepted | Both renders verified |
|---|---:|---:|---:|
| Coffee table, basket | 45 | 10 | 10 |
| Coffee table, wooden tray | 45 | 14 | 14 |
| Floor, basket | 45 | 33 | 33 |
| Floor, wooden tray | 45 | 33 | 33 |

Every pair had the same initial and subsequent state hashes across opposite goal assignments. All five objects contacted the intended support throughout the last 11 ticks. **90 starts failed the line-of-sight check**. We did not render them or sample replacements. The other 90 passed the two-camera check, with a minimum of 88 segmented front pixels over each of the first four objects. There are 24 matched workspace pairs at a fixed receiver and **10 object pairs** available in all four cells. This is not a background-only intervention. Do not compare two unpaired aggregate scores as a transfer effect.

## Recount and export

From the repository root, Python 3.10+ with NumPy and Pillow, no GPU, weights or original tasks:

```sh
D=experiments/shared/codex-187-atlas-low-workspaces
python scripts/vla_diag_atlas_low.py digest
python "$D/plan187.py"
python "$D/audit187.py" --export new-admission-directory
python -m unittest discover -s "$D"
```

The export contains one evaluator-only receipt per accepted start. The supplied CPU and camera evidence covers **only** the two opposing dual assignments `ap-br` and `ar-bp` at layout 0. Use `python scripts/vla_diag_atlas_low.py export --scene coffee_table--basket--akita_black_bowl--porcelain_mug --init 0 --goal ap-br --out new-episode-directory` to generate one of them. `manifest --out NEW.jsonl` on the compiler enumerates all 5,400 **candidates**, including untested layouts and rejected starts. Neither export is a policy input. Do not count unused combinations as evaluated tasks.

## Rebuild the physical gate

For a registered replication in a fresh directory use the exact 130 assets in `plan187.assets()` and the stack in [the original reset certificate](../codex-031-atlas/reset.json). Run `plan187.py --verify-assets` and `plan187.py --native` (with BDDL 1.0.1). Start `gate187.py` with CUDA visibility cleared. Use `--root NEW --shard -1` for the four CPU pilot pairs. After the pilot check, run shards 0–7 once each with `--pilot-pin` equal to the canonical pilot SHA-256. Replace `--shard N` by `--merge cpu` for the final CPU check. The canonical hash excludes the trailing line break. Each job has an exclusive output directory; do not relaunch an unresolved job.

For the EGL pass, use the same root and add `--gpu ID --cpu-pin HASH` for each shard, referencing the CPU pilot for shard −1 and the whole CPU panel for shards 0–7. The pilot list of eligible slots is empty, so this step does not bind EGL or execute a camera branch. For shards 0–7 use the **EGL** pilot pin and first check shard 0 separately. Finish with `--merge egl --pilot-pin EGL_PILOT --cpu-pin CPU_PANEL` (no GPU argument). Each accepted slot must reproduce the CPU state and match both views, segmentation counts and the antialiasing setting across assignments. Failed checks remain exclusions, never alternative sampled starts.
