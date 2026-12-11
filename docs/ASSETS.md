# Asset downloads and server migration

This is the asset README for the **frozen LIBERO-MOR v1 core release**. Its
manifest contains 13,200 perturbed variants and 200 unique paired clean episodes
per model. Downloading the core release does not download policy weights,
multi-GB simulator scenes, or the authors' experimental results.

The sections below distinguish a publicly obtainable baseline from a locally
converted or modified artifact. No additional policy training is required for
the released evaluation interface. An upstream LIBERO-finetuned checkpoint is
still an upstream checkpoint; it must not be replaced by that model's general
robotics/base checkpoint.

Links were recovered from locally saved upstream model cards and source
READMEs on 2026-12-11. Live HTTP verification was unavailable. Exact local
Hugging Face revision candidates, where retained by the download cache, are
recorded in [assets_sources.json](assets_sources.json). These cache records
are provenance clues, **not proof that every local file equals that revision**.
An unpinned download of `main` is not an exact reproduction of an older run.

## 1. Public simulator assets

| Resource | Source | Use |
| --- | --- | --- |
| LIBERO source and task definitions | [Lifelong-Robot-Learning/LIBERO](https://github.com/Lifelong-Robot-Learning/LIBERO) | Upstream task and success-checker reference. |
| LIBERO-Plus scene/object archive | [Sylvest/LIBERO-plus](https://huggingface.co/datasets/Sylvest/LIBERO-plus/tree/main) | Download `assets.zip`; includes additional scene, object and texture files required by the inherited loaders. |

The release already includes the **40 BDDL files and 40 paired initial-state
files** used by this protocol. Preserve those exact release files. A fresh
checkout of the upstream task bank, a regenerated seed schedule, or expanded
LIBERO-Plus suites is not a substitute for the frozen task/state pairing.
Training demonstrations and the LIBERO RLDS/LeRobot datasets are unnecessary
for evaluation-only reproduction.

On the new Linux server, choose a data disk with sufficient space:

```bash
export MOR_HOME=/path/on/data-disk/libero-mor-workspace
mkdir -p "$MOR_HOME/downloads" "$MOR_HOME/Model" "$MOR_HOME/cache" "$MOR_HOME/tmp"
export HF_HOME="$MOR_HOME/cache/huggingface"
export OPENPI_DATA_HOME="$MOR_HOME/cache/openpi"
export TMPDIR="$MOR_HOME/tmp"
python -m pip install -U huggingface_hub
hf download Sylvest/LIBERO-plus assets.zip --repo-type dataset \
  --local-dir "$MOR_HOME/downloads/libero-plus-assets"
```

Inspect the ZIP's directory layout before extracting, so that the final path
is `libero/libero/assets/scenes`, rather than an extra nested `assets/assets`.
From the LIBERO-MOR repository root, the release supports:

```bash
export LIBERO_CONFIG_PATH="$PWD/.cache/libero"
python scripts/configure_libero.py --assets "$MOR_HOME/assets" --check-assets
```

Expected asset directories include `scenes`, `textures`, `articulated_objects`,
`stable_hope_objects`, `stable_scanned_objects`, `turbosquid_objects`, and
`new_objects`. See [installation.md](installation.md) for EGL/Xvfb and package
installation. Reference simulator versions are Python 3.10, robosuite 1.4.1,
and MuJoCo 3.4.0.

The old server's asset directory has **not** been compared file by file to a
pinned upstream archive. Therefore its complete equivalence to a fresh
download is unresolved. Keep the old directory until any local XML, mesh,
texture or generated-object changes have been preserved as an overlay.

## 2. Policies used for the seven-model results

Model order follows the paper. Download the checkpoint and its processors,
statistics, action heads, and auxiliary files together.

| Model | Public checkpoint/source | Required companion files or caveat |
| --- | --- | --- |
| OpenVLA-OFT | [moojink/openvla-7b-oft-finetuned-libero-spatial-object-goal-10](https://huggingface.co/moojink/openvla-7b-oft-finetuned-libero-spatial-object-goal-10); [source](https://github.com/moojink/openvla-oft) | All weight shards and index, action head, proprio projector, tokenizer, processor and `dataset_statistics.json`. |
| π0.5 | [`gs://openpi-assets/checkpoints/pi05_libero/`](https://storage.googleapis.com/openpi-assets/checkpoints/pi05_libero/); [OpenPI source](https://github.com/Physical-Intelligence/openpi) | The historical run uses a **local PyTorch conversion**, not the GCS directory directly. Preserve that conversion for exact continuation; see below. The GCS link is an object-prefix reference, not necessarily a browsable index. |
| UniVLA | [qwbu/univla-7b-224-sft-libero](https://huggingface.co/qwbu/univla-7b-224-sft-libero); [source](https://github.com/OpenDriveLab/UniVLA) | Keep all four suite subdirectories (`univla-libero-spatial/object/goal/10`), including each `action_decoder.pt`, tokenizer and statistics. |
| GR00T-N1.7 | [nvidia/GR00T-N1.7-LIBERO](https://huggingface.co/nvidia/GR00T-N1.7-LIBERO); [source](https://github.com/NVIDIA/Isaac-GR00T) | All four `libero_*` inference checkpoints plus their `experiment_cfg` processors/statistics; also obtain Cosmos below. Training optimizer states are not required for inference. |
| AVA-VLA | [LiAuto-DSR/avavla-libero-4in1](https://huggingface.co/LiAuto-DSR/avavla-libero-4in1); [source](https://github.com/LiAuto-DSR/AVA-VLA) | In addition to model shards, keep action head, proprio projector, `vision_attn_weight_generator`, tokenizer, processor and statistics. Requires its compatible Transformers implementation. |
| TBD-VLA | [sean1295/tbdvla_libero](https://huggingface.co/sean1295/tbdvla_libero); [LeRobot fork](https://github.com/TBD-VLA/lerobot) | Keep `policy_preprocessor.json`, `policy_postprocessor.json`, both normalizer/unnormalizer safetensors, and the Qwen3-VL processor assets below. |
| CogACT (DB-CogACT LIBERO variant) | [Dexmal model organization](https://huggingface.co/Dexmal); local model card identifies `Dexmal/Dexbotic-Base` and `Qwen/Qwen2.5-7B` | **Exact checkpoint repository/revision unresolved.** The evaluated `CogACT-Libero` is a Dexbotic implementation, not `CogACT/CogACT-Base`. Preserve the existing checkpoint until its original download URL and byte equivalence are established. |

The CogACT distinction matters: the saved local model card describes
**DB-CogACT**, and its configuration points to Dexbotic/Qwen. Installing only
the Microsoft CogACT implementation or downloading the base CogACT model does
not recreate that evaluated policy.

For models with identified Hugging Face repositories:

```bash
hf download moojink/openvla-7b-oft-finetuned-libero-spatial-object-goal-10 \
  --local-dir "$MOR_HOME/Model/openvla-7b-oft-finetuned-libero-spatial-object-goal-10"
hf download qwbu/univla-7b-224-sft-libero \
  --local-dir "$MOR_HOME/Model/univla-7b-224-sft-libero"
hf download LiAuto-DSR/avavla-libero-4in1 \
  --local-dir "$MOR_HOME/Model/avavla-libero-4in1"
hf download sean1295/tbdvla_libero \
  --local-dir "$MOR_HOME/Model/tbdvla_libero"
hf download nvidia/GR00T-N1.7-LIBERO \
  --include 'README.md' 'libero_*/config.json' 'libero_*/model*.safetensors*' \
            'libero_*/experiment_cfg/*' \
  --local-dir "$MOR_HOME/Model/GR00T-N1.7-LIBERO"
```

These commands locate public assets; by default they download the current
upstream revision. For exact reproduction, add `--revision COMMIT_SHA` only
after establishing the intended snapshot from the saved provenance. Cached
revision candidates alone do not certify that local processor/configuration
edits or conversions have been reproduced.

## 3. Backbones, tokenizers and format conversion

| Consumer | Downloadable resource | Notes |
| --- | --- | --- |
| GR00T-N1.7 | [nvidia/Cosmos-Reason2-2B](https://huggingface.co/nvidia/Cosmos-Reason2-2B) | Gated model: request access and authenticate using your own Hugging Face account. Use **2B**, matching the local GR00T configuration. A link labelled 2B in the saved GR00T card points to 8B; the configuration and the Cosmos model card resolve the ambiguity. |
| TBD-VLA | [Qwen/Qwen3-VL-2B-Instruct](https://huggingface.co/Qwen/Qwen3-VL-2B-Instruct) | Its local inference adapter needs tokenizer/image-processor assets. A processor-only download need not duplicate the backbone's model weights when the trained policy checkpoint already contains them. |
| OpenPI | [PaliGemma SentencePiece tokenizer](https://storage.googleapis.com/big_vision/paligemma_tokenizer.model) | Preserve/cache `big_vision/paligemma_tokenizer.model`; the current offline worker explicitly requires it. |
| DB-CogACT | [Qwen/Qwen2.5-7B](https://huggingface.co/Qwen/Qwen2.5-7B), [openai/clip-vit-large-patch14-336](https://huggingface.co/openai/clip-vit-large-patch14-336), and [Dexmal/Dexbotic-Base](https://huggingface.co/Dexmal/Dexbotic-Base) | Explicit configuration references, not replacements for the evaluated LIBERO checkpoint. Recover the exact processor/backbone requirements from the saved [Dexbotic source](https://github.com/dexmal/dexbotic) and checkpoint. |

```bash
hf auth login
hf download nvidia/Cosmos-Reason2-2B \
  --local-dir "$MOR_HOME/Model/Cosmos-Reason2-2B"
hf download Qwen/Qwen3-VL-2B-Instruct \
  --include '*.json' '*.model' '*.txt' '*.jinja' \
  --local-dir "$MOR_HOME/processor-assets/qwen3-vl-2b"
```

Never commit Hugging Face tokens, GitHub credentials, or machine-specific
authentication directories to this repository. Follow each upstream asset's
license/access terms; this project does not redistribute those weights.

### π0.5 is a special migration case

The source checkpoint is publicly available at
`gs://openpi-assets/checkpoints/pi05_libero/`. The evaluated artifact is named
`pi05_libero_pytorch_retry2` locally and contains `model.safetensors`,
`config.json`, and `assets/` normalization statistics. That directory is a
local conversion and is **not certified byte-identical to a currently hosted
PyTorch checkpoint**. Keep it for continuation even though no new training was
performed.

In a compatible OpenPI environment, obtain the original JAX checkpoint with
its documented download helper (using `OPENPI_DATA_HOME` on the data disk):

```bash
uv run python -c "from openpi.shared import download; print(download.maybe_download('gs://openpi-assets/checkpoints/pi05_libero/'))"
```

Use the actual returned local path as `--checkpoint_dir` below. Do not change
the evaluation checkpoint to an unrelated π0 or π0.5 base model.

The saved OpenPI checkout documents conversion using:

```bash
# From a compatible OpenPI checkout after obtaining the original JAX checkpoint:
uv run examples/convert_jax_model_to_pytorch.py \
  --checkpoint_dir /path/to/original/jax/pi05_libero \
  --config_name pi05_libero \
  --output_path /path/to/converted/pi05_libero
```

This is a conversion recipe, not evidence that an arbitrary fresh conversion
equals the historical artifact. Preserve the converter version, checkpoint
statistics, tokenizer, and OpenPI/Transformers patches. The policy API exposes
LIBERO actions with 7 executed dimensions; a model's internal padded state or
action width must not be confused with the simulator action dimension.

## 4. Optional development assets

[rail-berkeley/octo-base](https://huggingface.co/rail-berkeley/octo-base),
[CogACT/CogACT-Base](https://huggingface.co/CogACT/CogACT-Base), and π0 were
development/smoke-test assets, not additional completed models in the
seven-model table. The exact source of the locally named
`octo-libero-100-finetuned` was not recovered; preserve it if continuing that
investigation. It is not needed to evaluate the seven baselines above.

The RobustVLA comparison uses a separate upstream project. The saved source
audit reported missing official language lookup files and irrelevant-object
generation assets; downloading the code ZIP alone does not establish a
complete, matched-policy comparison. See the local review-response audit
before scheduling that experiment.

## 5. What must be retained from the old server

These are project-created or not yet demonstrated recoverable from upstream:

- Raw clean/perturbed result JSONLs, their source snapshots and run metadata.
  Regenerating a CSV or figure does not replace the original observations.
- Frozen v1 and new v2 manifests, paired initial states, configuration,
  model contracts, custom operators/adapters and launch/analysis scripts.
- Later review-response code/data and `mor_core`, `audit_v2`, `results_v2`.
  These are **outside this frozen v1 core release**.
- The local π0.5 PyTorch conversion and any local checkpoint processor,
  tokenizer, statistics, source-code or simulator-asset changes.
- Modified external source trees and patched installed-library files.
  A package version or `pip freeze` alone cannot preserve source patches.

The author-facing migration kit provides a separate private inventory with
old-server paths and sizes. That inventory is deliberately outside the public
payload. It lists what to transfer; it does not contain the original result
datasets or constitute a completed backup.

For continuation, first restore the same artifacts and check file hashes;
then rebuild environments, remap old absolute paths, check headless rendering,
and run bounded clean paired smoke tests. Keep v1 and v2 results separate.
Changing the deployment paths can invalidate code-fingerprint gates: recreate
the required evidence rather than editing receipts to make them pass.
