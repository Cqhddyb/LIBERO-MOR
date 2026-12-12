"""Real-GPU PyTorch BF16 smoke tests for RTX 5090 (sm_120) / H20-3e (sm_90).

Automatically skipped on CPU-only environments without PyTorch/CUDA. On GPU nodes
(5090-12~15, H20-2~3), validates live ``nn.Module`` forward hooks, BF16 device/dtype
preservation during closed-loop ``GaugeInjectionHook``, Tier 1 & Tier 3
``UnifiedProbeDriver``, ``VRAMWatchdog``, and full Pillars 1-5 analytics driven by
real CUDA forward passes.
"""

from __future__ import annotations

import unittest
from dataclasses import dataclass
from typing import Any

import numpy as np

try:
    import torch
    import torch.nn as nn

    _HAS_CUDA = bool(torch.cuda.is_available())
except Exception:  # pragma: no cover
    torch = None  # type: ignore
    nn = None  # type: ignore
    _HAS_CUDA = False

from vla_diag_layer3.hooks_torch import (
    EpisodeProbeCache,
    UnifiedProbeDriver,
    VRAMWatchdog,
)
from vla_diag_layer3.probes_causal_dynamics import run_condition_shuffle_probe
from vla_diag_layer3.probes_ridge_gauge import fit_gauge_control_maps
from vla_diag_layer3.run_stage3d_zero import analyze_probe_cache


@dataclass
class _GpuMockObs:
    images: dict[str, np.ndarray]
    proprioception: dict[str, np.ndarray]
    language: str
    raw: dict[str, Any] | None = None


@unittest.skipUnless(_HAS_CUDA, "Requires PyTorch + CUDA GPU (5090-12~15 / H20-2~3)")
class TestRTX5090LivePyTorchProbes(unittest.TestCase):
    def test_bf16_cuda_cutpoint_capture_gauge_recovery_and_watchdog(self) -> None:
        assert torch is not None and nn is not None
        device = torch.device("cuda:0")
        torch.manual_seed(0)

        class _ToyBF16VLA(nn.Module):
            def __init__(self, d: int = 32) -> None:
                super().__init__()
                # Linear vision projection -> nonlinear VLM fusion -> action head
                # so input rotation+shift creates a true linear gauge shift at C1
                # that propagates nonlinearly into C2/C3 unless aligned at C1.
                self.vision = nn.Linear(d, d)
                self.fusion = nn.Sequential(nn.Linear(d, d), nn.GELU(), nn.LayerNorm(d))
                self.action_head = nn.Linear(d, 7)

            def forward(self, x: Any) -> Any:
                h1 = self.vision(x)
                h2 = self.fusion(h1)
                return self.action_head(h2)

        net = _ToyBF16VLA(32).to(device=device, dtype=torch.bfloat16).eval()

        class _Adapter:
            name = "ToyBF16-5090"

            def __init__(self, model: Any) -> None:
                self.model = model
                self.last_h1_dtype: Any = None
                self.last_h1_device: Any = None

            def get_probe_modules(self) -> dict[str, Any]:
                return {
                    "C1": self.model.vision,
                    "C2": self.model.fusion,
                    "C3": self.model.action_head,
                }

            @torch.no_grad()
            def predict(self, obs: _GpuMockObs) -> np.ndarray:
                x_np = obs.images["agentview_image"].reshape(1, 4, 32)
                x = torch.from_numpy(x_np).to(device=device, dtype=torch.bfloat16)
                out = self.model(x)  # (1, 4, 7)
                self.last_h1_dtype = out.dtype
                self.last_h1_device = out.device
                return out.mean(dim=1)[0].float().cpu().numpy()

        adapter = _Adapter(net)
        rng = np.random.default_rng(123)

        # Build 20 paired clean vs orthogonal-rotated (linear gauge shift) episodes on GPU.
        q_rot, _ = np.linalg.qr(rng.normal(0.0, 1.0, size=(32, 32)))
        shift = rng.normal(1.2, 0.2, size=(1, 32))

        n_eps, steps = 20, 8
        ep_ids, task_ids, suites = [], [], []
        c1_c, c2_c, c3_c = [], [], []
        c1_p, c2_p, c3_p = [], [], []
        a_c_list, a_p_list, eef_list = [], [], []
        clean_obs_list, pert_obs_list = [], []

        with UnifiedProbeDriver(adapter, store_dtype="float32") as drv:
            self.assertEqual(drv.tier, "pytorch")
            for ep in range(n_eps):
                base_proto = rng.normal(0.0, 1.0, size=(1, 32))
                for st in range(steps):
                    tok_c = (base_proto + rng.normal(0.0, 0.2, size=(4, 32))).astype(np.float32)
                    # Perturbed input shifts C1 smoothly (simulate invertible domain rotation).
                    tok_p = (tok_c @ q_rot + shift).astype(np.float32)
                    oc = _GpuMockObs(
                        images={"agentview_image": tok_c},
                        proprioception={"robot0_eef_pos": np.array([ep * 0.01, st * 0.01, 0.1], dtype=np.float32)},
                        language=f"task_{ep % 4}",
                    )
                    op = _GpuMockObs(
                        images={"agentview_image": tok_p},
                        proprioception={"robot0_eef_pos": np.array([ep * 0.01, st * 0.01, 0.1], dtype=np.float32)},
                        language=f"task_{ep % 4}",
                    )
                    ac, fc = drv.predict_step(oc)
                    ap, fp = drv.predict_step(op)
                    ep_ids.append(ep)
                    task_ids.append(ep % 4)
                    suites.append("libero_spatial")
                    c1_c.append(fc["C1_vision_encoder"])
                    c2_c.append(fc["C2_vlm_fusion"])
                    c3_c.append(fc["C3_action_head_in"])
                    c1_p.append(fp["C1_vision_encoder"])
                    c2_p.append(fp["C2_vlm_fusion"])
                    c3_p.append(fp["C3_action_head_in"])
                    a_c_list.append(ac)
                    a_p_list.append(ap)
                    eef_list.append(np.concatenate([oc.proprioception["robot0_eef_pos"], np.zeros(3, dtype=np.float32)]))
                    if ep >= 16:
                        clean_obs_list.append(oc)
                        pert_obs_list.append(op)

        cache = EpisodeProbeCache(
            episode_ids=np.asarray(ep_ids, dtype=np.int64),
            task_ids=np.asarray(task_ids, dtype=np.int64),
            suites=np.asarray(suites),
            cutpoints_clean={
                "C1_vision_encoder": np.stack(c1_c, axis=0),
                "C2_vlm_fusion": np.stack(c2_c, axis=0),
                "C3_action_head_in": np.stack(c3_c, axis=0),
            },
            cutpoints_pert={
                "C1_vision_encoder": np.stack(c1_p, axis=0),
                "C2_vlm_fusion": np.stack(c2_p, axis=0),
                "C3_action_head_in": np.stack(c3_p, axis=0),
            },
            pred_actions_clean=np.stack(a_c_list, axis=0),
            pred_actions_pert=np.stack(a_p_list, axis=0),
            expert_actions=np.stack(a_c_list, axis=0),
            gt_eef_6d=np.stack(eef_list, axis=0),
        )
        res = analyze_probe_cache(cache, gauge_cutpoint="C1_vision_encoder", n_cal_episodes=14, gauge_pca_dim=None, seed=0)
        self.assertGreater(res["gauge_control_offline"]["offline_r2_matched"], 0.60)
        self.assertLess(res["gauge_control_offline"]["offline_r2_shuffled_null"], 0.25)

        # Fit W_gauge & W_shuf and verify LIVE BF16 CUDA GaugeInjectionHook preserves dtype/device & reduces action error!
        g_map, null_map, _ = fit_gauge_control_maps(
            cache.cutpoints_pert["C1_vision_encoder"],
            cache.cutpoints_clean["C1_vision_encoder"],
            cache.episode_ids,
            n_cal_episodes=14,
            seed=0,
        )
        err_raw, err_gauge, err_shuf = [], [], []
        for oc, op in zip(clean_obs_list, pert_obs_list):
            ac = adapter.predict(oc)
            ap = adapter.predict(op)
            err_raw.append(float(np.linalg.norm(ap - ac)))

        with UnifiedProbeDriver(adapter, gauge_map=g_map, gauge_cutpoint="C1", store_dtype="float32") as drv_g:
            for op in pert_obs_list:
                ag, _ = drv_g.predict_step(op)
                self.assertEqual(adapter.last_h1_dtype, torch.bfloat16)
                self.assertEqual(adapter.last_h1_device, device)
                err_gauge.append(ag)

        with UnifiedProbeDriver(adapter, gauge_map=null_map, gauge_cutpoint="C1", store_dtype="float32") as drv_s:
            for op in pert_obs_list:
                as_, _ = drv_s.predict_step(op)
                err_shuf.append(as_)

        clean_ref = [adapter.predict(oc) for oc in clean_obs_list]
        mean_raw = float(np.mean(err_raw))
        mean_gauge = float(np.mean([np.linalg.norm(g - c) for g, c in zip(err_gauge, clean_ref)]))
        mean_shuf = float(np.mean([np.linalg.norm(s - c) for s, c in zip(err_shuf, clean_ref)]))
        self.assertLess(mean_gauge, mean_raw * 0.6)
        self.assertLess(mean_gauge, mean_shuf * 0.7)

        # Verify Pillar 5 forward Shuffle Response on real GPU forward passes.
        shuf_res = run_condition_shuffle_probe(adapter.predict, clean_obs_list[:12], seed=0)
        self.assertGreater(shuf_res["agentview"], 0.5)
        self.assertAlmostEqual(shuf_res["proprio"], 0.0, places=6)

        # Verify VRAMWatchdog reports live CUDA green status on RTX 5090.
        wd = VRAMWatchdog().check("rtx5090_smoke")
        self.assertTrue(wd["cuda"])
        self.assertEqual(wd["status"], "green")


if __name__ == "__main__":
    unittest.main()
