# Check simulator starts before spending the policy budget

[实验记录](../2027-01-02-codex-507-core-settling-trace.md) · [CPU check](../../../scripts/vla_diag_reset_witness.py) · [Historical tool vs Core](../codex-506-core-reset-witness/README.md) · [Pilot status](status.json)

**在加载模型前，先让两套评测环境做同一题的十拍物理静置。** 如果控制权交接前就有差异，不要先归因到上层、技能或模型。这个检查只看第一题、没有渲染；相同也不能替代全量逐题比对。

## On each evaluation host

Use a trusted checkout with the [simulator dependencies](../../../requirements-sim.txt), Numba and the standard LIBERO assets under `libero/libero/assets`. The [34-file inventory](scene.json) lists the required first-scene assets; they are not included in the repository. Only the fixed first spatial task and initial slot 0 are used. The diagnostic reads the pinned task and initialization files in this checkout, not an arbitrary installation's data directory. It runs no policy and does not use EGL or a GPU.

Choose the JIT setting **before** comparing, matching how the simulator will run. Use `on` for Numba enabled, `off` for `NUMBA_DISABLE_JIT=1`. This is not a search for a setting that gives a preferred score. Run separately on each host (the second command uses `host-b.json` instead). Use a new private output path outside the working tree. Never send the file to a policy or commit it.

```sh
python -B -I scripts/vla_diag_reset_witness.py capture --jit on --out /private/path/host-a.json
```

The script calls the original `reset_and_handover` with seed 61000. It records the state after restore, after each of ten 20 Hz control steps and at handover. A failed capture is not usable. The output path is created exclusively and never overwritten.

## Compare privately, share only the summary

```sh
python -B -I -S scripts/vla_diag_reset_witness.py compare /private/path/host-a.json /private/path/host-b.json --require-match --text
```

- Remove `--text` to see per-stage JSON. With `--require-match`, a completed comparison returns 0 for identical measured traces or 2 for a difference. Invalid inputs are errors, not observed mismatches. A changed manifest, scene, first-state file or protocol is rejected rather than measured as simulated motion. A different ordering of coordinates or contact IDs is not comparable.
- `restored_as_source` checks the first recorded state against the source float64 bytes. `first_difference.state_exact` distinguishes a difference on restore from one that appears later. Peak values include every sampled stage; the last row is the handover. A signed zero may change bytes with no numeric delta. **No numerical tolerance converts a mismatch to a match.**
- `qpos_max` and `qvel_max` mix component types. They are not lengths. `eef_mm` and `target_mm` are distances between corresponding gripper-site and target-body origins. Equal contact pairs do not establish equal forces. `references` compares just the final flattened state to the two public values in [506](../codex-506-core-reset-witness/README.md). A miss on both is not evidence that the host belongs to any specific group.
- A receipt checks self-consistency, not authenticity or independence. The check is blind to pixels, policy inputs, later contact, unobserved solver state, permissions and wall-clock fairness. After two full Core runs, use [the all-condition reader](../codex-504-core-handover-classes/README.md). Do not pool native Core and a tool agent's Pace results.

## Pilot disposition: no effect estimate

One of four planned CPU captures returned a complete receipt. A host health guard stopped the second dispatch; its execution state is unknown. The other two were not issued. The comparison is **unavailable**, not zero. No JIT contrast, physical error bound or historical explanation is reported. There is no `pilot.json`. The archived verifier and export code document the planned procedure, not completed evidence.

```sh
python -B -I -S -m unittest discover -s experiments/shared/codex-507-core-settling-trace -p 'test*.py'
```
