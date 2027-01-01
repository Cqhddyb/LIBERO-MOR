# One fixed OFT transfer profile, not an Atlas score

[Preregistration](../2027-01-01-codex-449-atlas-oft-transfer.md) · [Source commitment](../codex-007/oft.py) · [Common panel](../codex-257-atlas-policy-entry/README.md)

The historical multi-suite backend can change `unnorm_key` on every reset. That is not a valid rule for an independent task without a suite label. We keep the single setting used in the earlier object manipulation study, `libero_object_no_noops`, for **every** clean input. Missing statistics, fallback, extra fields, and truncated or oversize native responses are errors. This does not establish that this setting is optimal or that the panel is out of the training distribution.

`oft449.prepare` expects the native bottom-row-first wire, not a renderer buffer. It uses the pinned standalone adapter’s own 180° rotation and state conversion. If starting from a top-row-first RUA packet, convert to native layout **once** with [the layout codec](../../../scripts/vla_diag_rua_native_codec.py) before this boundary. `predict` calls an already verified, reset backend once for eight rows, preserving the original six-axis saturation and gripper helpers. Do not use the historical suite-selecting reset. A future runner must pin the complete snapshot (including any executable model code and tokenizer), upstream repository, environment and device, verify all eight old files before loading, explicitly select this key with no suite, seed at 60500, clear state and run under inference mode. This code is not a loader or a grant.

```sh
python -B -I experiments/shared/codex-449-atlas-oft-transfer/test449.py
```

Python 3.10+ with NumPy. Tests use synthetic values and a stand-in action head. No checkpoint, simulator, GPU or network required. The source commitment only checks the literal file list, not the availability of real weights. No trial IDs have been minted here.
