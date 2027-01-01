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
