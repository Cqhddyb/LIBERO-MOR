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
