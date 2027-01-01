# One fixed OFT transfer profile, not an Atlas score

[Preregistration](../2027-01-01-codex-449-atlas-oft-transfer.md) · [Source commitment](../codex-007/oft.py) · [Common panel](../codex-257-atlas-policy-entry/README.md)

The historical multi-suite backend can change `unnorm_key` on every reset. That is not a valid rule for an independent task without a suite label. We keep the single setting used in the earlier object manipulation study, `libero_object_no_noops`, for **every** clean input. Missing statistics, fallback, extra fields, and truncated or oversize native responses are errors. This does not establish that this setting is optimal or that the panel is out of the training distribution.

`oft449.prepare` expects the native bottom-row-first wire, not a renderer buffer. It uses the pinned standalone adapter’s own 180° rotation and state conversion. If starting from a top-row-first RUA packet, convert to native layout **once** with [the layout codec](../../../scripts/vla_diag_rua_native_codec.py) before this boundary. `predict` calls an already verified, reset backend once for eight rows, preserving the original six-axis saturation and gripper helpers. Do not use the historical suite-selecting reset. A future runner must pin the complete snapshot (including any executable model code and tokenizer), upstream repository, environment and device, verify all eight old files before loading, explicitly select this key with no suite, seed at 60500, clear state and run under inference mode. This code is not a loader or a grant.

```sh
python -B -I experiments/shared/codex-449-atlas-oft-transfer/test449.py
```

Python 3.10+ with NumPy. Tests use synthetic values and a stand-in action head. No checkpoint, simulator, GPU or network required. The source commitment only checks the literal file list, not the availability of real weights. No trial IDs have been minted here.

## Verify the 25-file upstream snapshot first

[Manifest](snapshot.json) · [Offline verifier](snapshot449.py) · [Prior asset notes](../../../docs/ASSETS.md)

Use the exact public revision `638918f3d1c2e43a39a8a20772bdb8b91835e4b7` of `moojink/openvla-7b-oft-finetuned-libero-spatial-object-goal-10`. Obtain the original bytes, including tokenizer, model code, auxiliary heads, adapter and metadata. Use a separate, quiescent directory of regular files, not a link farm, the managed cache, or a Git checkout with extra metadata. Do not remove files from a managed cache to make the check pass.

```sh
D=experiments/shared/codex-449-atlas-oft-transfer
python -B -I -S "$D/snapshot449.py"                         # checked_payloads: 0
python -B -I -S "$D/snapshot449.py" --snapshot /path/to/copy  # checked_payloads: 25
python -B -I -S "$D/test_snapshot449.py"
```

Python 3.10+, standard library. The first command checks the manifest against the eight historical commitments and the distribution metadata. The second additionally reads 15,939,168,050 bytes and checks every SHA-256 and the fixed statistics key. The local acquisition passed both levels. The manifest is a commitment to the downloaded release, not a signature or a license to execute its Python or deserialize its `.pt` files.

**Do not point `get_vla` at the verified source directory.** The upstream `openvla-oft` checkout recorded in the asset notes (`e4287e9…`) updates the local auto-map and may replace model code. The old checkout also had local changes. A future inference worker must separately pin the executable code and demonstrate that its load path leaves the input bytes intact. No model or simulator was started by this step.

## Source selection and the Direct / delegated control boundary

[Code commitments](code.json) · [Static checker](code449.py) · [Candidate policy](external449.py) · [Transport test](transport449.py)

The implementation uses the in-tree adapter, not upstream `get_vla`. Its constructor registers local classes, then uses Transformers auto classes with `trust_remote_code=True`. **Do not run it on an arbitrary snapshot.** Both source revisions are listed in `docs/assets_sources.json`. Of the three Python files in the admitted checkpoint, configuration matches the public OFT source exactly; processing has five additional blank lines, and modeling adds a scheduler call in the diffusion path. That is not the selected L1 path. Keep both identities pinned. This is not evidence that the old modified checkout was identical.

```sh
# Check the three source differences, normalization and index, not weight values:
python -B -I -S "$D/code449.py" --snapshot /path/to/copy --repo /path/to/pinned-oft
# NumPy only, no model or GPU; exercises the real client, worker and queue:
python -B -I "$D/transport449.py"
python -B -I "$D/test_external449.py"
```

The first command checks 982 **index entries**, not tensor contents. The synthetic run keeps text, both views and proprioception identical and changes the host's role, grant and task fields. No role flag enters the policy. A stale action inserted before the second reset must disappear. Every proposal has eight rows. Each role transmits 70 distinct input packets and consumes 560 commands. The fixture checks their bytes, not merely equal end scores. This is not a policy rollout, a hand-back under load, or a timing result.

For a **future qualified host** only: `OFT449_SOURCE` must be an isolated export of `prismatic/` and just `experiments/robot/{openvla_utils,robot_utils}.py` from the admitted OFT tree. `OFT449_TRANSFORMERS` is the exact `src/transformers` export of the listed fork. No overlays, links, or generated bytecode. The manifest pins the two inventories by Git paths, sizes and object IDs (85 and 1,669 entries); ten OFT blobs and the fork entry file additionally have direct SHA-256 checks. The initial inspection used only these eleven source blobs and tree metadata. The subsequent complete code-export check is below. `OFT449_SNAPSHOT` is the isolated checkpoint. Use a fresh empty `HF_MODULES_CACHE` outside the three read-only input trees, `HF_HUB_OFFLINE=1`, `TRANSFORMERS_OFFLINE=1`, `-B -I`, and one approved accelerator. Require a trusted, separately verified dependency stack and cold import state. The pre-load checks and post-load byte check do not sandbox arbitrary code. No runtime, GPU, model loading or evaluation is authorized here.

## Check both code exports offline

The [follow-up export receipt](exports.json) covers all 85 + 1,669 paths, including repeated Git objects. It is distinct from the earlier eleven-file inspection. To reproduce it with two **already available, trusted** Git clones containing the specified commits, export to new empty directories. No upstream code needs to run. Example in Bash from this repository root:

```bash
set -euo pipefail
D=experiments/shared/codex-449-atlas-oft-transfer
mkdir oft-export fork-export
git --no-lazy-fetch -C "$OFT_GIT" archive e4287e94541f459edc4feabc4e181f537cd569a8 \
  prismatic experiments/robot/openvla_utils.py experiments/robot/robot_utils.py | tar -x -C oft-export
git --no-lazy-fetch -C "$FORK_GIT" archive bc339d9ad707454c0c115970db43c260067c61ab \
  src/transformers | tar -x -C fork-export
python -B -I -S "$D/exports449.py" oft-export fork-export/src/transformers
```

Keep these exports outside version control. The checker compares the aggregate of path, size and Git blob ID to the previously pinned inventories, checks the eleven additional SHA-256 values and distinguishes the proposed policy identity from five prior or pending identities. This does not inspect private attempt journals, prove camera parity, or authorize a pilot. It does **not** verify the Python environment or load a policy.

## Runtime preflight: a candidate environment, not a loaded policy

[Dependency lock](runtime.json) · [Offline checks](runtime449.py) · [Record](../2027-01-01-codex-449-atlas-oft-transfer.md)

Use a separate inspector (Python 3.10+, `packaging` 26.4 for this check). None of these commands installs packages, executes the exports, deserializes a checkpoint, reserves a GPU or creates an attempt. The inspector uses **target** CPython 3.10.22, Linux x86-64, manylinux 2.28 markers even on Windows. Leave the upstream code outside the inspector's Python path.

```bash
D=experiments/shared/codex-449-atlas-oft-transfer
python -B -I "$D/runtime449.py"
python -B -I "$D/test_runtime449.py"
# Optional checks when the corresponding exact artifacts are available:
python -B -I "$D/runtime449.py" --sources oft-export fork-export/src/transformers
python -B -I "$D/runtime449.py" --metadata /path/to/metadata
python -B -I "$D/runtime449.py" --wheels /path/to/exact-wheelhouse
python -B -I "$D/runtime449.py" --layer /path/to/isolated-target
```

- The default checks 62 distribution identities, 80 active dependency edges and 12 guards from the pinned fork. `--sources` additionally checks both export inventories and reads the fork guards as syntax, not code. `--metadata` expects the selected filenames with `.metadata` appended. It checks the raw metadata digests, re-evaluates the target environment markers from the original bytes and checks the active requirements against the lock. The two PyTorch index entries lack sizes, not SHA-256 commitments.
- `--wheels` requires an exclusive directory, verifies every wheel **before** opening its internal metadata, and does not install it. `--layer` checks the names and metadata in a dedicated unpacked target and rejects duplicate distributions, a second Transformers tree and conflicting package names. It **cannot** establish that all installed bytes are correct. Never add an untrusted target to the inspector environment. Before any approved loading test, independently verify the actual installed files, packages, credentials isolation, offline settings, device and import paths. Run the worker with isolated, bytecode-free Python and no site initialization; use only vetted, explicit import paths. No `.pth` hooks or host packages.
- This is **not** an installation of the training project. Its `pyproject.toml` at `e4287e9…` (SHA-256 `f0c820b3ee1dc9e4d379d1d28b3558c6cb0c5106fb6fb5ecb4abb46e377125cc`) specifies Torch 2.2.0, torchvision 0.17.0 and a different Transformers source. This candidate uses Torch 2.7.1+cu128 and torchvision 0.22.1+cu128 with the explicit 4.40.1 OFT fork above, **not** a generic Transformers wheel. No TensorFlow training stack is present. The existing adapter provides import placeholders and PIL resize/crop. Use an isolated process: the robot helper changes JSON serialization on import, and the platform constants inspect the command line. A generic package named `experiments` can capture the namespace even if the OFT directory was prepended. Only `transformers` should be present in its exported parent directory.
- `timm` 0.9.10, `tokenizers` 0.19.1, `draccus` 0.8.0 and `sentencepiece` 0.1.99 are fixed. `diffusers` is present because the action-head module imports its scheduler even on the L1 path. Hub metadata must satisfy the fork without the adapter's version workaround. The reported metadata checks are not a binary compatibility test, proof of identical historical preprocessing, a successful CUDA import, or a third model on the common panel.

### Check the actual distribution bytes, offline

```bash
python -B -I -S "$D/test_binary449.py"
python -B -I -S "$D/binary449.py" /path/to/exact-wheelhouse /path/to/cpython-3.10.22+20261009-x86_64-unknown-linux-gnu-install_only_stripped.tar.gz
```

[Binary receipt](binary.json) · [Verifier](binary449.py). A standard-library check distinct from the metadata resolver. Both the wheel bytes and the SHA-256 and length of **each** `RECORD` member are required (the record itself is bound by the archive). A vendored metadata file remains ordinary package data. Only the 13 identical empty, non-executable `nvidia/__init__.py` entries share a destination. Interpreter links are validated but never materialized. No package installation, `.pth` processing or policy inference occurs. The Linux tree has 21,712 unique files; the combined sorted path → size, digest and executable-bit identity is `865b36a4786ed5181622d4847b50b1121b67cbc69564ede940a35ab94aa1411a`. To check a previously staged private Linux tree, add `--installed /path/to/runtime` (regular owner-read or owner-read-execute files only). A matching inventory is **not** a native import test.

### Linux: separate staging from execution

The [stager](stage449.py) is standard library only. Use the system interpreter in CPU-only mode, not the downloaded one. Use private absolute paths on a trusted local filesystem. The inputs are `assets/wheels/`, the single archive under `assets/python/`, and the verified source exports at `assets/source/oft` and `assets/source/fork/transformers`. Supply an owner-only (0700) destination parent, with neither `runtime/` nor `runtime.index.json` present. Never use an active environment as the target.

```bash
umask 077
export CUDA_VISIBLE_DEVICES=''
/usr/bin/python3 -B -I -S "$D/test_stage449.py"
/usr/bin/python3 -B -I -S "$D/stage449.py" "$ASSETS" "$PRIVATE_PARENT"
```

The stager uses exclusive file creation relative to directory descriptors without following symlinks. It compares the source inventories, archive receipts, path index and an independent readback. If interrupted, quarantine that output: **do not launch it or install over it**. The resulting index belongs outside Git and must match the fixed aggregate, not a self-supplied digest. Staging does not import vendor code, use the checkpoint, request a device or allocate an evaluation key.

### Probe the actual Python packages without loading a model

[CPU probe](imports449.py) · [Observation](imports.json) · [Tests](test_imports449.py). This is separate from staging. Only for a trusted and already verified installation. The probe requests the adapter's **actual** offline imports and Auto registrations, then intercepts `from_pretrained` exactly once with a nonexistent path. It runs the installed PIL fallback on two distinct synthetic ramps. The CPU-only availability overrides are for this probe, not the GPU worker. The trusted parent must verify both sources and the immutable tree before and after the probe. The process audit hook is a tripwire, not an OS sandbox.

- Layout: `ROOT/runtime`, `ROOT/assets/source`, and a minimal `ROOT/assets/kit` mirroring the directory structure of this repository. The latter needs only `docs/assets_sources.json`, `experiments/shared/codex-007/oft.py` (literal values only), `libero/libero/benchmark/vla_adapters.py` and this study's `binary449.py`, `binary.json`, `runtime.json`, `oft449.py`, `external449.py`, `code449.py`, `code.json`, `snapshot449.py`, `snapshot.json`. Do **not** add the whole kit to `sys.path`.
- From a separate CPU-only trusted supervisor, pass the result of `imports449.environment(empty_private_home)` as the entire environment, the same empty absolute directory as `cwd`, `[str(root/'runtime/python/bin/python3.10'), '-B', '-I', '-S', '-', str(root)]` as argv and the pinned `imports449.py` bytes on stdin. Use a fresh home each time. Inspect stderr separately; require exit zero and compare the parsed stdout to `imports.json`.
- The observed extra path was Torch's own private, one-file JIT directory. Its only template was byte-matched and its path removed. The Transformers fork reimports its root while initializing its processor, changing the path **type** but not the directory. The actual module, spec, independent resolver, package versions and routes were checked. This does not verify a tokenizer, checkpoint-specific dynamic classes, weights, model actions, latency or simulator trajectories.

### Check the dynamic code and tokenizer separately

[Full snapshot readback](snapshot_readback.json) · [CPU projection](dynamic449.py) · [Result](dynamic.json). First verify the full 25-file tree independently; the inspector reads that tree, not the child. `complete_checkout_verified=false` is scoped to the snapshot-difference checker: the other two source trees are checked separately in `stage449.sources`.

After successful staging and CPU imports, a trusted parent may use the same isolated process layout with `dynamic449.py` as the script and the absolute stage root as its only argument. Supply a JSON object on stdin mapping each of the **12** names in `dynamic449.INPUTS` to the base64 of its exact upstream file bytes. No checkpoint tensors or other names. Only run the verified sources in a fresh restricted environment. This executes upstream code, not a model forward pass. The script rechecks the earlier imports, authenticates the projection against the frozen manifest, checks all three dynamic modules against the source in a fresh cache, and tests the real processor and tokenizer. No worker, model, action, physical episode or GPU is requested.

The observed 12 channels are **two** distinct camera inputs each processed for two visual encoders, not twelve cameras. Identical prompt tokenization across the two views, finite BF16 pixels and matching eight-dimensional q01/q99 proprioception are input checks, not proof that a policy uses those channels. Synthetic rejection cases: `python -B -I -S "$D/test_dynamic449.py"`.
