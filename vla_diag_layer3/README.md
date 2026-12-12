# `vla_diag_layer3` — Stage 3A Controls & INTACT-Grade Stage 3D Probe Suite

Drop-in Python package implementing `LAYER3_ATTRIBUTION_SPEC.md` (VLA-Diag v2.0 Layer 3) for the verified cluster topology:
- **`5090-12~15`**: Four **8× RTX 5090 (32 GB VRAM/GPU = 32 GPUs total, 256 GB/node, `/data`)** nodes.
- **`H20-2 / H20-3`**: Two **8× H20-3e (141 GB HBM3/GPU, `/data2`; never write to `~` on `H20-3`)** nodes for 7B BF16 LoRA / Full-FT escalation.

## Modules
- `stats.py`: Overflow-safe Exact McNemar test, vectorized suite-stratified task-clustered paired bootstrap 95% CI ($B=10{,}000$), Holm-Bonferroni, Pearson/Spearman/First-Difference ($r_\Delta$)/partial correlations, and Section 6.1 `Type A / B / C / D / Mixed` classifier.
- `stage3a_controls.py`: Zero-training controls `3A-1` (language 5-way + tokenizer truncation audit), `3A-2` (`action_delay` replan-horizon sweep + queue alignment), `3A-3` (atomic all-key proprio replacement w/ post-wait `snapshot_clean`, coherent 8-D `apply_8d_proprio_sensor_noise` including unit-quaternion axis-angle noise & `[0.0, 0.04]` gripper clip, plus `norm_stats` z-score shock), `3A-4` (view-isolation occlusion), resolution-scaled `scale_motion_blur_kernel` (`256×256` lock), and `Stage3APolicyWrapper`.
- `probes_geometry.py`: INTACT Pillars 1 & 3 — `SRS` (Eq. 6), `r_eff`, exact $\chi$-distribution radial CV $\eta_\chi$, mean pairwise cosine, Centered Linear CKA, cosine drift, standardized $k$NN-15 overlap ($\mathcal{O}_{15}$), pointwise action $R^2$, and `C1 -> C2 -> C3` collapse profiling.
- `probes_ridge_gauge.py`: INTACT Pillars 2 & 4 — strict episode-disjoint split & CV, transition features $[z_t; z_{t+1}; z_{t+1}-z_t; z_t \odot z_{t+1}]$, dual frozen Ridge (`Clean->Pert` vs `Pert->Pert`) for Action/Obj-3D/Visual-EEF/Task-ID, and Clean↔Perturbed Linear Gauge Control (`W_gauge` + mandatory `W_shuf` null).
- `probes_causal_dynamics.py`: INTACT Pillars 5 & 6 — zero-backprop 4-channel Condition Shuffle Response ($\Delta_{\text{sep}}$, Eq. 14), multi-modal gradient cosine conflict matrix, occlusion target-BBox-hit stratification, action-delay overshoot/oscillation/chunk-jump/phase diagnostics, and $t+\Delta$ forward-dynamics probe.
- `hooks_torch.py`: Lazy-`torch` **4-tier `UnifiedProbeDriver`** covering all 12 adapters (Tier 1 In-Process PyTorch `get_probe_modules()`, Tier 2 Isolated RPC `set_probe_config(cutpoints, gauge_spec)` + `serialize_gauge_spec`, Tier 3 `INTACT-zero` `probe_mode=True` eager override, Tier 4 JAX/Flax `predict_with_probes`), live closed-loop `GaugeInjectionHook`, attention diagnostics, RTX 5090 / H20 `VRAMWatchdog`, and compressed `.npz` `EpisodeProbeCache`.
- `report_builder.py`: Validated exporters for `artifacts/layer3a_controls.json` and `artifacts/layer3_attribution_report.json` (4D Diagnostic Card schema).

## Offline Smoke Verification (Zero GPU Required)
```bash
python -m unittest discover -s vla_diag_layer3/tests -v
python -m vla_diag_layer3.run_stage3a --dry-run-synthetic --output-json /tmp/layer3a_demo.json
python -m vla_diag_layer3.run_stage3d_zero --mode synthetic-demo --output-json /tmp/layer3d_demo.json
```

## Running on `5090-12~15` / `H20-2~3`
```bash
# Single-node 8-GPU Stage 3A on 5090-13 (/data):
LIBERO_REPO=/data/chenqihang/vla-diag POLICY=openvla_oft CHECKPOINT=/data/chenqihang/checkpoints/... \
  CONTROL=3A-1 SUITE=libero_spatial bash vla_diag_layer3/scripts/launch_5090_stage3a_3d.sh

# Multi-node 24-GPU global sharding across 5090-12/13/14 (set NODE_SHARD_OFFSET=0, 8, 16):
MODE=multi_node NODE_SHARD_OFFSET=0 GLOBAL_NUM_SHARDS=24 LIBERO_REPO=/data/chenqihang/vla-diag \
  bash vla_diag_layer3/scripts/launch_5090_stage3a_3d.sh

# Stage 3D-Zero unified 4-tier capture + optional live Gauge Control:
STAGE=3D GPU_IDS="0" OPERATOR=motion_blur SEVERITY=3 LIBERO_REPO=/data/chenqihang/vla-diag \
  bash vla_diag_layer3/scripts/launch_5090_stage3a_3d.sh
```
