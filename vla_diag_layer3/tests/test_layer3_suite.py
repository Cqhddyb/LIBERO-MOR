"""Comprehensive unit & synthetic end-to-end tests for vla_diag_layer3."""

from __future__ import annotations

import json
import math
import tempfile
import unittest
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from vla_diag_layer3.hooks_torch import (
    EpisodeProbeCache,
    UnifiedProbeDriver,
    apply_gauge_to_array,
    compute_attention_diagnostics,
    deserialize_gauge_spec,
    detect_adapter_tier,
    resolve_probe_modules,
    serialize_gauge_spec,
)
from vla_diag_layer3.probes_causal_dynamics import (
    analyze_action_delay_trajectory,
    compute_bbox_occlusion_fraction,
    compute_gradient_cosine_matrix,
    evaluate_forward_dynamics_probe,
    run_condition_shuffle_probe,
    stratify_occlusion_by_target_hit,
)
from vla_diag_layer3.probes_geometry import (
    centered_linear_cka,
    chi_radial_cv,
    compute_action_alignment,
    compute_representation_geometry,
    effective_rank,
    mean_cosine_drift,
    profile_layerwise_collapse,
    standardized_knn_overlap,
)
from vla_diag_layer3.probes_ridge_gauge import (
    build_intact_transition_features,
    episode_disjoint_split,
    evaluate_dual_ridge_regression,
    evaluate_dual_task_id_probe,
    fit_gauge_control_maps,
)
from vla_diag_layer3.run_stage3a import (
    aggregate_jsonl_to_layer3a_report,
    build_libero_policy_kwargs,
    run_synthetic_stage3a_demo,
)
from vla_diag_layer3.run_stage3d_zero import _make_synthetic_cache, run_synthetic_stage3d_demo
from vla_diag_layer3.stage3a_controls import (
    ActionDelayScheduleController,
    AtomicProprioDropoutControl,
    Stage3AConfig,
    Stage3APolicyWrapper,
    apply_8d_proprio_sensor_noise,
    apply_stage3a_language_control,
    apply_stage3a_view_occlusion,
    compute_zero_norm_shock,
    scale_motion_blur_kernel,
)
from vla_diag_layer3.stats import (
    classify_root_cause,
    compute_recovery_ratio,
    exact_mcnemar_test,
    first_difference_correlation,
    holm_bonferroni,
    pearson_r,
    spearman_rho,
    suite_stratified_paired_bootstrap_ci,
    task_centered_partial_correlation,
)


@dataclass
class _MockObs:
    images: dict[str, np.ndarray]
    proprioception: dict[str, np.ndarray]
    language: str
    raw: dict[str, Any] | None = None


class TestStatsAndDecisionTree(unittest.TestCase):
    def test_exact_mcnemar_known_values_and_overflow_safety(self) -> None:
        # 0 vs 10 discordant -> exact two-sided p = 2 * (1/2)^10 = 1/512
        a = [0] * 10 + [1] * 5
        b = [1] * 10 + [1] * 5
        res = exact_mcnemar_test(a, b)
        self.assertEqual(res["a_only_success"], 0)
        self.assertEqual(res["b_only_success"], 10)
        self.assertAlmostEqual(res["p_value"], 2.0 / 1024.0, places=12)

        # Symmetric discordant -> p = 1.0
        res_sym = exact_mcnemar_test([1, 1, 1, 0, 0, 0], [0, 0, 0, 1, 1, 1])
        self.assertAlmostEqual(res_sym["p_value"], 1.0, places=12)

        # Large n overflow test (n=2000 discordant)
        res_big = exact_mcnemar_test([0] * 2000, [1] * 2000)
        self.assertEqual(res_big["n_discordant"], 2000)
        self.assertGreaterEqual(res_big["p_value"], 0.0)
        self.assertLess(res_big["p_value"], 1e-100)

    def test_holm_bonferroni_and_correlations(self) -> None:
        adj = holm_bonferroni([0.04, 0.01, 0.03, 0.20])
        self.assertAlmostEqual(adj[1], 0.04, places=10)
        self.assertAlmostEqual(adj[2], 0.09, places=10)
        self.assertAlmostEqual(adj[0], 0.09, places=10)
        self.assertAlmostEqual(adj[3], 0.20, places=10)

        x = [1.0, 2.0, 3.0, 4.0, 5.0]
        y = [2.0, 4.0, 6.0, 8.0, 10.0]
        self.assertAlmostEqual(pearson_r(x, y), 1.0, places=10)
        self.assertAlmostEqual(spearman_rho(x, [1.0, 10.0, 100.0, 1000.0, 10000.0]), 1.0, places=10)
        fd = first_difference_correlation([0.1, 0.2, 0.3], [0.4, 0.8, 0.4], [0.2, 0.2, 0.2], [0.5, 0.8, 0.3])
        self.assertAlmostEqual(fd["r_delta_pearson"], 1.0, places=10)
        pc = task_centered_partial_correlation(
            [10.0, 11.0, 12.0, 100.0, 101.0, 102.0],
            [1.0, 2.0, 3.0, 1.0, 2.0, 3.0],
            ["t1", "t1", "t1", "t2", "t2", "t2"],
        )
        self.assertAlmostEqual(pc["r_partial_pearson"], 1.0, places=10)

    def test_suite_stratified_bootstrap_ci(self) -> None:
        rng = np.random.default_rng(7)
        suites, tasks, clean, pert, fixed = [], [], [], [], []
        for s in ("libero_spatial", "libero_object", "libero_goal", "libero_10"):
            for t in range(10):
                for _ in range(5):
                    suites.append(s)
                    tasks.append(t)
                    clean.append(1 if rng.random() < 0.95 else 0)
                    pert.append(1 if rng.random() < 0.10 else 0)
                    fixed.append(1 if rng.random() < 0.80 else 0)
        ci = suite_stratified_paired_bootstrap_ci(
            suites, tasks, num_a=pert, num_b=fixed, mode="recovery", ref_clean=clean, ref_pert=pert, n_bootstrap=2000, seed=1
        )
        self.assertEqual(ci["n_tasks"], 40)
        self.assertEqual(ci["n_suites"], 4)
        self.assertLess(ci["ci95"][0], ci["point"])
        self.assertGreater(ci["ci95"][1], ci["point"])
        self.assertGreater(ci["point"], 0.65)

    def test_section61_root_cause_decision_tree(self) -> None:
        self.assertEqual(classify_root_cause(r_eng=0.72).tag, "Type A")
        self.assertEqual(classify_root_cause(r_eng=0.10, r_id=0.75, r_ood=0.60, delta_clean_pp=-1.5).tag, "Type B")
        self.assertEqual(classify_root_cause(r_eng=0.10, r_id=0.80, r_ood=0.25, delta_clean_pp=-1.0).tag, "Type C")
        self.assertEqual(classify_root_cause(r_eng=0.10, r_id=0.85, r_ood=0.50, delta_clean_pp=-1.0).tag, "Type C")
        self.assertEqual(classify_root_cause(r_eng=0.05, r_id=0.30, r_ood=0.10).tag, "Type D")
        self.assertEqual(classify_root_cause(r_eng=0.05, r_id=0.75, r_ood=0.60, delta_clean_pp=-12.0).tag, "Type D")
        self.assertEqual(classify_root_cause(r_eng=0.05, r_id=0.50, r_ood=0.45).tag, "Mixed / Partial")
        self.assertIsNone(compute_recovery_ratio(0.90, 0.85, 0.90, min_gap=0.10))


class TestStage3AControls(unittest.TestCase):
    def test_3a1_language_micro_controls_and_truncation(self) -> None:
        orig = "pick up the black bowl between the plate and the ramekin and place it on the plate"
        v1, m1 = apply_stage3a_language_control(orig, "v1_legacy_distractor", severity=1)
        self.assertEqual(v1, orig + " Then straighten the table.")
        self.assertTrue(m1["has_trailing_period"])

        po, mpo = apply_stage3a_language_control(orig, "punct_only", severity=1)
        self.assertEqual(po, orig + ".")
        self.assertTrue(mpo["has_trailing_period"])

        norm, mn = apply_stage3a_language_control(orig, "distractor_normalized", severity=2, seed=3)
        self.assertFalse(mn["has_trailing_period"])
        self.assertIn(";", norm)

        pref, _ = apply_stage3a_language_control(orig, "prefix_distractor", severity=1, seed=3)
        self.assertTrue(pref.endswith(orig))

        # SmolVLA 48-token truncation audit on realistic LIBERO-10 multi-subgoal S3 instruction
        libero10_instr = (
            "put the white mug on the left plate and put the yellow and white mug on the right plate"
        )
        _, mf = apply_stage3a_language_control(
            libero10_instr,
            "length_matched_filler",
            severity=3,
            tokenizer_max_length=48,
            prompt_overhead_tokens=8,
        )
        self.assertTrue(mf["truncated"])
        self.assertGreater(mf["overflow_tokens"], 0)

    def test_3a2_action_delay_schedule_controller(self) -> None:
        # Chunk predicts ramp [[1,0..], [2,0..], [3,0..], [4,0..]] * 0.1
        chunk = np.zeros((4, 7), dtype=np.float32)
        chunk[:, 0] = [0.1, 0.2, 0.3, 0.4]

        ctrl = ActionDelayScheduleController(delay_steps=2, replan_horizon=2, queue_mode="naive_fifo")
        ctrl.reset()
        a0 = ctrl.step_policy(lambda: chunk)
        a1 = ctrl.step_policy(lambda: chunk)
        a2 = ctrl.step_policy(lambda: chunk)
        self.assertAlmostEqual(float(a0[0]), 0.0, places=6)
        self.assertAlmostEqual(float(a1[0]), 0.0, places=6)
        self.assertAlmostEqual(float(a2[0]), 0.1, places=6)

        # drop_stale_head skips index 0,1 and immediately queues index 2 (0.3)
        ctrl_stale = ActionDelayScheduleController(delay_steps=2, replan_horizon=2, queue_mode="drop_stale_head")
        ctrl_stale.reset()
        ctrl_stale.step_policy(lambda: chunk)
        ctrl_stale.step_policy(lambda: chunk)
        a2_stale = ctrl_stale.step_policy(lambda: chunk)
        self.assertAlmostEqual(float(a2_stale[0]), 0.3, places=6)

    def test_3a3_atomic_proprio_no_sticky_zeros_and_norm_shock(self) -> None:
        ctrl = AtomicProprioDropoutControl(drop_prob=1.0, replacement="clean_hold", seed=0)
        ctrl.reset()
        # Step 0 initializes clean_hold with step-0 clean state
        p0 = ctrl.process({"robot0_eef_pos": np.array([1.0, 2.0, 3.0]), "robot0_joint_pos": np.array([0.5, -0.5])})
        np.testing.assert_allclose(p0["robot0_eef_pos"], [1.0, 2.0, 3.0])
        # Step 1 still holds clean step-0 state (never corrupted to zero!)
        p1 = ctrl.process({"robot0_eef_pos": np.array([9.0, 9.0, 9.0]), "robot0_joint_pos": np.array([8.0, 8.0])})
        np.testing.assert_allclose(p1["robot0_eef_pos"], [1.0, 2.0, 3.0])
        np.testing.assert_allclose(p1["robot0_joint_pos"], [0.5, -0.5])

        # train_mean replacement
        ctrl_m = AtomicProprioDropoutControl(
            drop_prob=1.0,
            replacement="train_mean",
            train_means={"robot0_eef_pos": np.array([0.2, 0.3, 0.4])},
        )
        ctrl_m.reset()
        pm = ctrl_m.process({"robot0_eef_pos": np.array([1.0, 2.0, 3.0])})
        np.testing.assert_allclose(pm["robot0_eef_pos"], [0.2, 0.3, 0.4])

        shock = compute_zero_norm_shock({"state": {"mean": [3.0, 4.0], "std": [1.0, 1.0]}})
        self.assertAlmostEqual(shock["l2_zscore_shock"], 5.0, places=8)

    def test_3a4_view_occlusion_and_wrapper(self) -> None:
        imgs = {
            "agentview_image": np.full((64, 64, 3), 200, dtype=np.uint8),
            "robot0_eye_in_hand_image": np.full((64, 64, 3), 200, dtype=np.uint8),
        }
        out, masks = apply_stage3a_view_occlusion(imgs, view_mode="agentview_only", coverage_fraction=0.25, episode_seed=5)
        self.assertGreater(float(np.mean(masks["agentview_image"])), 0.12)
        self.assertEqual(float(np.mean(masks["robot0_eye_in_hand_image"])), 0.0)
        self.assertEqual(int(np.min(out["robot0_eye_in_hand_image"])), 200)

        class _DummyAdapter:
            name = "dummy"
            def reset(self) -> None:
                pass
            def predict(self, obs: Any) -> np.ndarray:
                return np.array([1.0 if obs.language.endswith(".") else 0.0] + [0.0] * 6, dtype=np.float32)
            def close(self) -> None:
                pass

        wrapper = Stage3APolicyWrapper(_DummyAdapter(), Stage3AConfig(control_id="3A-1", variant="punct_only"))
        wrapper.reset(episode_seed=1)
        act = wrapper.predict(_MockObs(images=imgs, proprioception={}, language="put bowl on plate"))
        self.assertAlmostEqual(float(act[0]), 1.0, places=6)


class TestINTACTWhiteBoxProbes(unittest.TestCase):
    def test_pillar1_and_3_geometry_cka_knn(self) -> None:
        # Exact chi(1) CV = sqrt(pi/2 - 1) and smooth continuity across k=500 boundary
        self.assertAlmostEqual(chi_radial_cv(1.0), math.sqrt(math.pi / 2.0 - 1.0), places=10)
        self.assertAlmostEqual(chi_radial_cv(500.0), chi_radial_cv(500.0001), places=7)

        rng = np.random.default_rng(123)
        z_iso = rng.normal(0.0, 1.0, size=(3000, 32))
        g_iso = compute_representation_geometry(z_iso)
        self.assertGreater(g_iso["r_eff"], 30.0)
        self.assertGreater(g_iso["srs"], 92.0)

        # Rank-1 collapsed representation
        v = rng.normal(0.0, 1.0, size=(1, 32))
        z_col = rng.normal(5.0, 0.2, size=(500, 1)) @ v
        g_col = compute_representation_geometry(z_col)
        self.assertAlmostEqual(effective_rank(z_col), 1.0, places=5)
        self.assertLess(g_col["srs"], 5.0)
        self.assertGreater(g_col["mean_pairwise_cosine"], 0.99)

        # CKA invariance to orthogonal rotation & scaling (both N>D and N<D)
        q, _ = np.linalg.qr(rng.normal(0.0, 1.0, size=(32, 32)))
        self.assertAlmostEqual(centered_linear_cka(z_iso[:400], 2.5 * (z_iso[:400] @ q) + 7.0), 1.0, places=10)
        z_wide = rng.normal(0.0, 1.0, size=(20, 64))
        q_wide, _ = np.linalg.qr(rng.normal(0.0, 1.0, size=(64, 64)))
        self.assertAlmostEqual(centered_linear_cka(z_wide, z_wide @ q_wide), 1.0, places=10)

        # kNN-15 exact self-overlap == 1.0
        self.assertAlmostEqual(standardized_knn_overlap(z_iso[:200], z_iso[:200], k=15), 1.0, places=10)
        drift = mean_cosine_drift(z_iso[:200], z_iso[:200])
        self.assertAlmostEqual(drift["cosine_drift"], 0.0, places=10)

        aa = compute_action_alignment(z_iso[:200, :7], z_iso[:200, :7], knn_k=15)
        self.assertAlmostEqual(aa["action_r2"], 1.0, places=10)
        self.assertAlmostEqual(aa["action_cka"], 1.0, places=10)

        prof = profile_layerwise_collapse({"C1_vision_encoder": z_iso[:200]}, {"C1_vision_encoder": z_iso[:200]})
        self.assertAlmostEqual(prof["C1_vision_encoder"]["cka_clean_pert"], 1.0, places=10)

    def test_pillar2_and_4_dual_ridge_and_gauge_control(self) -> None:
        # Episode-disjointness & transition boundary safety
        ep_ids = np.repeat(np.arange(20), 10)
        tr, te = episode_disjoint_split(ep_ids, test_fraction=0.2, seed=0)
        self.assertTrue(set(ep_ids[tr].tolist()).isdisjoint(set(ep_ids[te].tolist())))
        feats, starts = build_intact_transition_features(np.ones((200, 8)), ep_ids, stride=1)
        self.assertEqual(feats.shape, (20 * 9, 32))
        self.assertTrue(np.all(ep_ids[starts] == ep_ids[starts + 1]))

        # Linear Gauge Shift -> Clean->Pert drops, Pert->Pert & Gauge stay high!
        c_shift = _make_synthetic_cache(mode="linear_gauge_shift", n_episodes=30, steps_per_ep=15, latent_dim=32, seed=1)
        zc = c_shift.cutpoints_clean["C1_vision_encoder"]
        zp = c_shift.cutpoints_pert["C1_vision_encoder"]
        dual_shift = evaluate_dual_ridge_regression(zc, zp, c_shift.expert_actions, c_shift.episode_ids, seed=1)
        self.assertLess(dual_shift["clean_to_pert_r2"], 0.25)
        self.assertGreater(dual_shift["pert_to_pert_r2"], 0.70)
        self.assertEqual(dual_shift["diagnosis"], "linearly_recoverable_shift")

        g_map, null_map, g_sum = fit_gauge_control_maps(zp, zc, c_shift.episode_ids, n_cal_episodes=20, seed=1)
        self.assertGreater(g_sum["offline_r2_matched"], 0.90)
        self.assertLess(g_sum["offline_r2_shuffled_null"], 0.05)
        self.assertEqual(g_map.transform(zp[:4]).shape, zp[:4].shape)
        self.assertTrue(null_map.is_shuffled_null)

        # Irreversible Collapse -> BOTH Clean->Pert and Pert->Pert collapse!
        c_coll = _make_synthetic_cache(mode="irreversible_collapse", n_episodes=30, steps_per_ep=15, latent_dim=32, seed=2)
        dual_coll = evaluate_dual_ridge_regression(
            c_coll.cutpoints_clean["C1_vision_encoder"],
            c_coll.cutpoints_pert["C1_vision_encoder"],
            c_coll.expert_actions,
            c_coll.episode_ids,
            seed=2,
        )
        self.assertLess(dual_coll["pert_to_pert_r2"], 0.25)
        self.assertEqual(dual_coll["diagnosis"], "irreversible_info_loss")

        # 40-way / 10-way Task-ID probe
        tid = evaluate_dual_task_id_probe(zc, zp, c_shift.task_ids, c_shift.episode_ids, seed=1)
        self.assertGreater(tid["clean_to_clean_acc"], 0.90)
        self.assertGreater(tid["pert_to_pert_acc"], 0.90)

    def test_pillar5_and_6_shuffle_dynamics_attention_and_cache(self) -> None:
        rng = np.random.default_rng(99)
        obs_list = []
        spans = []
        for i in range(24):
            obs_list.append(
                _MockObs(
                    images={
                        "agentview_image": np.full((8, 8, 3), i * 10, dtype=np.float32),
                        "robot0_eye_in_hand_image": np.full((8, 8, 3), (24 - i) * 10, dtype=np.float32),
                    },
                    proprioception={"robot0_eef_pos": np.array([float(i), 0.0, 0.0], dtype=np.float32)},
                    language=f"task_{i}; clause_{i % 4}",
                )
            )
            spans.append(f"clause_{i % 4}")

        # Policy depends ONLY on agentview + true_instr (ignores proprio & wrist!)
        def _vision_lang_only_policy(o: _MockObs) -> np.ndarray:
            av = float(np.mean(o.images["agentview_image"])) / 240.0
            tid = float(int(o.language.split(";")[0].split("_")[1])) / 24.0
            return np.array([av, tid, av + tid, 0.0, 0.0, 0.0, 0.0], dtype=np.float64)

        shuf = run_condition_shuffle_probe(_vision_lang_only_policy, obs_list, distractor_spans=spans, seed=0)
        self.assertGreater(shuf["agentview"], 0.4)
        self.assertGreater(shuf["true_instr"], 0.4)
        self.assertAlmostEqual(shuf["proprio"], 0.0, places=8)
        self.assertAlmostEqual(shuf["wrist"], 0.0, places=8)
        self.assertAlmostEqual(shuf["distractor_clause"], 0.0, places=8)

        # Gradient cosine conflict detection
        gmat = compute_gradient_cosine_matrix(
            {"clean": np.array([1.0, 0.0]), "delay": np.array([-1.0, 0.0]), "blur": np.array([0.8, 0.6])}
        )
        self.assertEqual(len(gmat["negative_conflicts"]), 2)
        self.assertAlmostEqual(gmat["negative_conflicts"][0]["cosine"], -1.0, places=8)

        # BBox occlusion stratification
        mask = np.zeros((20, 20), dtype=bool)
        mask[0:10, 0:10] = True
        self.assertAlmostEqual(compute_bbox_occlusion_fraction(mask, (0, 0, 10, 10)), 1.0, places=8)
        self.assertAlmostEqual(compute_bbox_occlusion_fraction(mask, (10, 10, 20, 20)), 0.0, places=8)
        strat = stratify_occlusion_by_target_hit(
            [
                {"success": True, "target_bbox_occluded_frac": 0.05},
                {"success": True, "target_bbox_occluded_frac": 0.30},
                {"success": False, "target_bbox_occluded_frac": 0.80},
            ]
        )
        self.assertAlmostEqual(strat["unoccluded_target"]["sr"], 1.0)
        self.assertAlmostEqual(strat["heavily_occluded"]["sr"], 0.0)

        # Action-delay trajectory dynamics
        t = np.arange(40, dtype=np.float64)
        eef = np.stack([0.01 * t + 0.02 * ((-1.0) ** t), np.zeros_like(t), np.zeros_like(t)], axis=1)
        actions = np.zeros((40, 7), dtype=np.float64)
        for k in range(0, 40, 8):
            actions[k:, 0] += 0.5  # strong jump every 8 steps (chunk boundary)
        dyn = analyze_action_delay_trajectory(eef, actions, target_grasp_pos=np.array([0.2, 0.0, 0.0]), replan_horizon=8)
        self.assertGreater(dyn["chunk_boundary_jump_ratio"], 5.0)
        self.assertGreater(dyn["oscillation_high_freq_ratio"], 0.5)

        # Forward dynamics probe
        c_shift = _make_synthetic_cache(mode="linear_gauge_shift", n_episodes=20, steps_per_ep=15, latent_dim=24, seed=5)
        fwd = evaluate_forward_dynamics_probe(
            c_shift.cutpoints_clean["C3_action_head_in"],
            c_shift.cutpoints_pert["C3_action_head_in"],
            c_shift.gt_eef_6d,
            c_shift.episode_ids,
            delta_steps=5,
            seed=5,
        )
        self.assertEqual(fwd["delta_steps"], 5)
        self.assertIn("clean_to_clean_r2", fwd)

        # Attention diagnostics & module resolution contract
        attn = np.zeros((1, 2, 4, 6), dtype=np.float64)
        attn[..., 0:2] = 0.05  # true instr tokens
        attn[..., 2:4] = 0.45  # distractor tokens hijacked!
        ad = compute_attention_diagnostics(
            attn,
            true_instr_mask=np.array([1, 1, 0, 0, 0, 0], dtype=bool),
            distractor_mask=np.array([0, 0, 1, 1, 0, 0], dtype=bool),
        )
        self.assertAlmostEqual(ad["distractor_attn_hijack_ratio"], 0.90, places=8)

        class _HookAdapter:
            def get_probe_modules(self) -> dict[str, Any]:
                return {"C1": "mod_c1", "C2": "mod_c2", "C3": "mod_c3"}

        mods = resolve_probe_modules(_HookAdapter())
        self.assertEqual(mods["C1_vision_encoder"], "mod_c1")
        self.assertEqual(mods["C3_action_head_in"], "mod_c3")

        # EpisodeProbeCache round-trip
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "cache.npz"
            c_shift.save(p)
            loaded = EpisodeProbeCache.load(p)
            np.testing.assert_allclose(loaded.cutpoints_clean["C1_vision_encoder"], c_shift.cutpoints_clean["C1_vision_encoder"])
            self.assertEqual(loaded.metadata["synthetic_mode"], "linear_gauge_shift")


class TestEndToEndSyntheticCLIs(unittest.TestCase):
    def test_synthetic_stage3a_and_stage3d_json_artifacts(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            p3a = Path(tmp) / "layer3a_controls.json"
            rep3a = run_synthetic_stage3a_demo(p3a, n_bootstrap=500)
            self.assertEqual(rep3a["schema_version"], "vla-diag-layer3a-v2.0")
            loaded3a = json.loads(p3a.read_text(encoding="utf-8"))
            oft_norm = [r for r in loaded3a["records"] if r["model"] == "OpenVLA-OFT" and r["variant"] == "distractor_normalized"][0]
            self.assertEqual(oft_norm["verdict_3a"], "Type A")
            self.assertFalse(oft_norm["pass_to_3b"])

            p3d = Path(tmp) / "layer3_attribution_report.json"
            rep3d = run_synthetic_stage3d_demo(p3d)
            self.assertEqual(rep3d["schema_version"], "vla-diag-layer3-v2.0")
            loaded3d = json.loads(p3d.read_text(encoding="utf-8"))
            tags = {a["model"]: a["final_attribution_tag"] for a in loaded3d["attributions"]}
            self.assertEqual(tags["pi0.5"], "Type C")
            self.assertEqual(tags["UniVLA"], "Type D")


class _MockHookHandle:
    def __init__(self, hooks: list[Any], fn: Any):
        self._hooks = hooks
        self._fn = fn

    def remove(self) -> None:
        if self._fn in self._hooks:
            self._hooks.remove(self._fn)


class _MockModule:
    """Minimal nn.Module-compatible stub supporting register_forward_hook on NumPy arrays."""

    def __init__(self, offset: float = 0.0):
        self.offset = float(offset)
        self.hooks: list[Any] = []

    def register_forward_hook(self, fn: Any) -> _MockHookHandle:
        self.hooks.append(fn)
        return _MockHookHandle(self.hooks, fn)

    def __call__(self, x: np.ndarray) -> np.ndarray:
        out = x + self.offset
        for fn in list(self.hooks):
            ret = fn(self, (x,), out)
            if ret is not None:
                out = ret
        return out


class TestFourTierUnifiedProbeDriverAndLayer0Addenda(unittest.TestCase):
    def _make_gauge_map(self, dim: int = 8) -> Any:
        c_shift = _make_synthetic_cache(
            mode="linear_gauge_shift", n_episodes=20, steps_per_ep=10, latent_dim=dim, seed=7
        )
        g_map, _, _ = fit_gauge_control_maps(
            c_shift.cutpoints_pert["C1_vision_encoder"],
            c_shift.cutpoints_clean["C1_vision_encoder"],
            c_shift.episode_ids,
            n_cal_episodes=14,
            seed=7,
        )
        return g_map

    def test_tier1_pytorch_capture_and_live_gauge_injection(self) -> None:
        dim = 8
        g_map = self._make_gauge_map(dim=dim)

        class _PyTorchPolicy:
            name = "OpenVLA-OFT-mock"

            def __init__(self) -> None:
                self.c1 = _MockModule(1.0)
                self.c2 = _MockModule(2.0)
                self.c3 = _MockModule(0.5)

            def get_probe_modules(self) -> dict[str, Any]:
                return {"C1": self.c1, "C2": self.c2, "C3": self.c3}

            def predict(self, obs: Any) -> np.ndarray:
                base = np.ones((1, 4, dim), dtype=np.float32) * float(np.mean(obs.images["agentview_image"]))
                h1 = self.c1(base)
                h2 = self.c2(h1)
                h3 = self.c3(h2)
                return np.mean(h3[0], axis=0)[:7]

        pol = _PyTorchPolicy()
        obs = _MockObs(
            images={"agentview_image": np.full((8, 8, 3), 2.0, dtype=np.float32)},
            proprioception={},
            language="pick bowl",
        )
        self.assertEqual(detect_adapter_tier(pol)[0], "pytorch")

        with UnifiedProbeDriver(pol, store_dtype="float32") as drv:
            a_raw, feats = drv.predict_step(obs)
            self.assertEqual(set(feats.keys()), {"C1_vision_encoder", "C2_vlm_fusion", "C3_action_head_in"})
            self.assertEqual(feats["C1_vision_encoder"].shape, (dim,))
            np.testing.assert_allclose(feats["C1_vision_encoder"], np.full(dim, 3.0), atol=1e-5)
        self.assertEqual(len(pol.c1.hooks), 0)

        with UnifiedProbeDriver(pol, gauge_map=g_map, gauge_cutpoint="C1", store_dtype="float32") as drv:
            a_gauge, _ = drv.predict_step(obs)
        self.assertEqual(len(pol.c1.hooks), 0)
        self.assertGreater(float(np.linalg.norm(a_gauge - a_raw)), 0.1)

        # Multi-camera shared vision encoder (like pi0.5 calling C1 for cam0, cam1, dummy_zero_cam2):
        # C1 must aggregate across views rather than being overwritten by the trailing zero camera!
        class _MultiCamPolicy:
            def __init__(self) -> None:
                self.c1 = _MockModule(0.0)
                self.c3 = _MockModule(0.0)

            def get_probe_modules(self) -> dict[str, Any]:
                return {"C1": self.c1, "C3": self.c3}

            def predict(self, obs_val: Any) -> np.ndarray:
                v0 = self.c1(np.full((1, 2, dim), obs_val, dtype=np.float32))
                _v1 = self.c1(np.full((1, 2, dim), obs_val * 0.5, dtype=np.float32))
                _dummy = self.c1(np.zeros((1, 2, dim), dtype=np.float32))
                for step_i in range(3):
                    h3 = self.c3(np.full((1, 2, dim), float(step_i + 1), dtype=np.float32))
                return np.mean(v0 + h3, axis=(0, 1))[:7]

        mpol = _MultiCamPolicy()
        with UnifiedProbeDriver(mpol, cutpoints=("C1", "C3"), store_dtype="float32") as drv:
            _, f_a = drv.predict_step(2.0)
            _, f_b = drv.predict_step(6.0)
        # C1 averaged (2.0 + 1.0 + 0.0)/3 = 1.0 vs (6.0 + 3.0 + 0.0)/3 = 3.0 (NOT 0.0!)
        np.testing.assert_allclose(f_a["C1_vision_encoder"], np.full(dim, 1.0), atol=1e-5)
        np.testing.assert_allclose(f_b["C1_vision_encoder"], np.full(dim, 3.0), atol=1e-5)
        # C3 kept final ODE step = 3.0
        np.testing.assert_allclose(f_a["C3_action_head_in"], np.full(dim, 3.0), atol=1e-5)

    def test_tier2_rpc_probe_config_and_gauge_spec_roundtrip(self) -> None:
        dim = 8
        g_map = self._make_gauge_map(dim=dim)

        # Verify JSON-safe serialization round-trip preserves exact transform output.
        spec = serialize_gauge_spec(g_map, "C1", mode="delta_shift", as_lists=True)
        wire = json.loads(json.dumps(spec))
        cp, g_rebuilt, mode = deserialize_gauge_spec(wire)
        self.assertEqual(cp, "C1_vision_encoder")
        self.assertEqual(mode, "delta_shift")
        sample = np.ones((1, 3, dim), dtype=np.float32) * 1.5
        np.testing.assert_allclose(
            apply_gauge_to_array(sample, g_map, mode="delta_shift"),
            apply_gauge_to_array(sample, g_rebuilt, mode="delta_shift"),
            atol=1e-4,
        )

        class _RpcPolicyProxy:
            name = "GR00T-N1.7-rpc-mock"

            def __init__(self) -> None:
                self.probe_cfg: tuple[Any, Any] = (None, None)
                self.last_diagnostics: dict[str, Any] = {}

            def set_probe_config(self, cutpoints: Any = None, gauge_spec: Any = None) -> None:
                self.probe_cfg = (cutpoints, gauge_spec)

            def predict(self, obs: Any) -> np.ndarray:
                z1 = np.ones((1, 2, dim), dtype=np.float32) * 2.0
                if self.probe_cfg[1] is not None:
                    _, g_worker, g_mode = deserialize_gauge_spec(self.probe_cfg[1])
                    z1 = apply_gauge_to_array(z1, g_worker, mode=g_mode)
                self.last_diagnostics = {
                    "probe_features": {"C1": z1, "C2": z1 + 1.0, "C3": z1 + 2.0}
                }
                return np.mean(z1[0], axis=0)[:7]

        rpc_pol = _RpcPolicyProxy()
        obs = _MockObs(images={}, proprioception={}, language="pick bowl")
        self.assertEqual(detect_adapter_tier(rpc_pol)[0], "rpc")

        with UnifiedProbeDriver(rpc_pol, store_dtype="float32") as drv:
            a_raw, feats = drv.predict_step(obs)
            self.assertEqual(rpc_pol.probe_cfg[0], ("C1", "C2", "C3"))
            self.assertEqual(set(feats.keys()), {"C1_vision_encoder", "C2_vlm_fusion", "C3_action_head_in"})
        self.assertEqual(rpc_pol.probe_cfg, (None, None))

        with UnifiedProbeDriver(
            rpc_pol, gauge_map=g_map, gauge_cutpoint="C1", rpc_json_lists=True, store_dtype="float32"
        ) as drv:
            a_gauge, _ = drv.predict_step(obs)
            self.assertIsInstance(rpc_pol.probe_cfg[1]["weight"], list)
        self.assertEqual(rpc_pol.probe_cfg, (None, None))
        self.assertGreater(float(np.linalg.norm(a_gauge - a_raw)), 0.1)

    def test_tier3_intact_cuda_graph_probe_mode_toggle_and_restore(self) -> None:
        dim = 8

        class _IntactZeroMock:
            name = "INTACT-zero-junhanpro-mock"

            def __init__(self) -> None:
                self.probe_mode = False
                self.encoder = _MockModule(0.5)
                self.predictor = _MockModule(1.0)
                self.intent_head_in = _MockModule(1.5)

            def get_probe_modules(self) -> dict[str, Any]:
                if not self.probe_mode:
                    raise RuntimeError("CUDA Graph active; set probe_mode=True before attaching hooks.")
                return {"C1": self.encoder, "C2": self.predictor, "C3": self.intent_head_in}

            def predict(self, obs: Any) -> np.ndarray:
                x = np.ones((1, 2, dim), dtype=np.float32)
                h3 = self.intent_head_in(self.predictor(self.encoder(x)))
                return np.mean(h3[0], axis=0)[:7]

        pol = _IntactZeroMock()
        obs = _MockObs(images={}, proprioception={}, language="place mug")
        self.assertEqual(detect_adapter_tier(pol)[0], "intact_cuda_graph")
        self.assertFalse(pol.probe_mode)

        with UnifiedProbeDriver(pol, store_dtype="float32") as drv:
            self.assertTrue(pol.probe_mode)
            _, feats = drv.predict_step(obs)
            self.assertEqual(set(feats.keys()), {"C1_vision_encoder", "C2_vlm_fusion", "C3_action_head_in"})
        self.assertFalse(pol.probe_mode)

        # Verify restore even on exception inside context.
        with self.assertRaises(RuntimeError):
            with UnifiedProbeDriver(pol, store_dtype="float32"):
                self.assertTrue(pol.probe_mode)
                raise RuntimeError("simulated rollout error")
        self.assertFalse(pol.probe_mode)

    def test_tier4_jax_predict_with_probes_and_gauge_fn(self) -> None:
        dim = 8
        g_map = self._make_gauge_map(dim=dim)

        class _JaxPi0FastMock:
            name = "pi0-fast-jax-mock"
            supports_torch_hooks = False

            def get_probe_modules(self) -> None:
                return None

            def predict_with_probes(
                self,
                obs: Any,
                lang: str,
                state: Any,
                cutpoints: tuple[str, ...] = ("C1", "C2", "C3"),
                gauge_fn: Any = None,
            ) -> tuple[np.ndarray, dict[str, np.ndarray]]:
                z1 = np.ones((dim,), dtype=np.float32) * 2.0
                if gauge_fn is not None and getattr(gauge_fn, "cutpoint_short", None) == "C1":
                    z1 = gauge_fn(z1)
                probes = {"C1": z1, "C2": z1 + 0.5, "C3": z1 + 1.0}
                return z1[:7], {k: probes[k] for k in cutpoints}

        jax_pol = _JaxPi0FastMock()
        obs = _MockObs(
            images={"agentview_image": np.zeros((8, 8, 3), dtype=np.uint8)},
            proprioception={"robot0_eef_pos": np.zeros(3, dtype=np.float32)},
            language="open drawer",
        )
        # resolve_probe_modules must return {} without crashing when get_probe_modules() -> None.
        self.assertEqual(resolve_probe_modules(jax_pol), {})
        self.assertEqual(detect_adapter_tier(jax_pol)[0], "jax")

        with UnifiedProbeDriver(jax_pol, store_dtype="float32") as drv:
            a_raw, feats = drv.predict_step(obs)
            self.assertEqual(set(feats.keys()), {"C1_vision_encoder", "C2_vlm_fusion", "C3_action_head_in"})

        with UnifiedProbeDriver(jax_pol, gauge_map=g_map, gauge_cutpoint="C1", store_dtype="float32") as drv:
            a_gauge, _ = drv.predict_step(obs)
        self.assertGreater(float(np.linalg.norm(a_gauge - a_raw)), 0.1)

    def test_layer0_addenda_resolution_scaled_blur_8d_proprio_and_wait_snapshot(self) -> None:
        # 256x256 exact identity + RoboTwin 240x320 fractional match + odd >= 3 at 128x128
        self.assertEqual(scale_motion_blur_kernel(0, 256, 256), 0)
        self.assertEqual([scale_motion_blur_kernel(k, 256, 256) for k in (5, 9, 15)], [5, 9, 15])
        self.assertEqual([scale_motion_blur_kernel(k, 240, 320) for k in (5, 9, 15)], [5, 9, 15])
        for k in (5, 9, 15):
            scaled_128 = scale_motion_blur_kernel(k, 128, 128)
            self.assertGreaterEqual(scaled_128, 3)
            self.assertEqual(scaled_128 % 2, 1)

        # 8-D proprio_sensor_noise: S0 identity, S3 unit-norm quat preservation & gripper [0, 0.04] clip
        clean_prop = {
            "robot0_joint_pos": np.zeros(7, dtype=np.float32),
            "robot0_joint_vel": np.zeros(7, dtype=np.float32),
            "robot0_eef_pos": np.array([0.1, -0.2, 0.3], dtype=np.float32),
            "robot0_eef_quat": np.array([0.0, 0.0, 0.0, 1.0], dtype=np.float64),
            "robot0_gripper_qpos": np.array([0.039, 0.001], dtype=np.float32),
        }
        s0 = apply_8d_proprio_sensor_noise(clean_prop, severity=0, seed=123, step_index=0)
        for k in clean_prop:
            np.testing.assert_array_equal(s0[k], clean_prop[k])

        for step in range(25):
            s3 = apply_8d_proprio_sensor_noise(clean_prop, severity=3, seed=123, step_index=step)
            self.assertAlmostEqual(float(np.linalg.norm(s3["robot0_eef_quat"])), 1.0, places=12)
            self.assertGreaterEqual(float(np.min(s3["robot0_gripper_qpos"])), 0.0)
            self.assertLessEqual(float(np.max(s3["robot0_gripper_qpos"])), 0.04)
        # Non-trivial rotation applied on quat
        s3_0 = apply_8d_proprio_sensor_noise(clean_prop, severity=3, seed=123, step_index=0)
        self.assertGreater(float(np.linalg.norm(s3_0["robot0_eef_quat"] - clean_prop["robot0_eef_quat"])), 1e-4)

        # Post-wait clean snapshot prevents p=1.0 clean_hold from degenerating to zero or step-0 drift
        ctrl = AtomicProprioDropoutControl(drop_prob=1.0, replacement="clean_hold", seed=9)
        ctrl.snapshot_clean({"robot0_eef_pos": np.array([0.5, 0.6, 0.7], dtype=np.float32)})
        out0 = ctrl.process({"robot0_eef_pos": np.array([9.9, 9.9, 9.9], dtype=np.float32)})
        np.testing.assert_allclose(out0["robot0_eef_pos"], np.array([0.5, 0.6, 0.7], dtype=np.float32))

        # Verify LIBERO-MOR create_policy kwargs contract (checkpoint_path vs model_path & single-suite OFT guard)
        kw_pi05 = build_libero_policy_kwargs("pi05", checkpoint="/ckpts/pi05", suites=["libero_spatial"])
        self.assertEqual(kw_pi05["checkpoint_path"], "/ckpts/pi05")
        self.assertEqual(kw_pi05["suite"], "libero_spatial")
        kw_oft = build_libero_policy_kwargs("openvla_oft", checkpoint="/ckpts/oft", suites=["libero_10"])
        self.assertEqual(kw_oft["model_path"], "/ckpts/oft")
        self.assertEqual(kw_oft["suite"], "libero_10")
        with self.assertRaises(ValueError):
            build_libero_policy_kwargs("openvla_oft", checkpoint="/ckpts/oft", suites=["libero_spatial", "libero_10"])

    def test_stage3a_cross_operator_and_severity_baseline_resolution(self) -> None:
        # 3A-3 contrasts proprio_dropout_hold against proprio_dropout_zero:p100_zero, and
        # 3A-2 S3 (delay5_h1_drop_stale) contrasts against S2 delay3_h8_naive.
        rows = []
        for task_id in range(10):
            for seed_idx in range(2):
                base = {"model": "TestVLA", "suite": "libero_spatial", "task_id": task_id, "seed_index": seed_idx}
                rows.append({**base, "condition": "clean", "operator": "clean", "severity": "S0", "control_id": "clean", "variant": "clean", "success": True})
                rows.append({**base, "condition": "stage3a", "operator": "action_delay", "severity": "S2", "control_id": "3A-2", "variant": "delay3_h8_naive", "success": False})
                rows.append({**base, "condition": "stage3a", "operator": "action_delay", "severity": "S3", "control_id": "3A-2", "variant": "delay5_h1_drop_stale", "success": True})
                rows.append({**base, "condition": "stage3a", "operator": "proprio_dropout_zero", "severity": "S3", "control_id": "3A-3", "variant": "p100_zero", "success": False})
                rows.append({**base, "condition": "stage3a", "operator": "proprio_dropout_hold", "severity": "S3", "control_id": "3A-3", "variant": "p100_clean_hold", "success": task_id < 8})
                rows.append({**base, "condition": "stage3a", "operator": "distractor_instruction", "severity": "S1", "control_id": "3A-1", "variant": "v1_legacy_distractor", "success": False})
                rows.append({**base, "condition": "stage3a", "operator": "distractor_instruction", "severity": "S1", "control_id": "3A-1", "variant": "punct_only", "success": True})
                rows.append({**base, "condition": "stage3a", "operator": "distractor_instruction", "severity": "S1", "control_id": "3A-1", "variant": "distractor_normalized", "success": False})
        rep = aggregate_jsonl_to_layer3a_report(rows, manifest_sha256="sha-test", n_bootstrap=200)
        by_var = {r["variant"]: r for r in rep["records"]}
        self.assertAlmostEqual(by_var["delay5_h1_drop_stale"]["sr_pert_base"], 0.0, places=6)
        self.assertAlmostEqual(by_var["delay5_h1_drop_stale"]["r_eng"], 1.0, places=6)
        self.assertEqual(by_var["delay5_h1_drop_stale"]["verdict_3a"], "Type A")
        self.assertAlmostEqual(by_var["p100_clean_hold"]["sr_pert_base"], 0.0, places=6)
        self.assertAlmostEqual(by_var["p100_clean_hold"]["r_eng"], 0.8, places=6)
        self.assertEqual(by_var["p100_clean_hold"]["verdict_3a"], "Type A")

        # Verify float-boundary min_gap=0.10 (0.75 - 0.65 = 0.09999999999999998 in IEEE-754)
        self.assertAlmostEqual(compute_recovery_ratio(0.75, 0.65, 0.70) or -1.0, 0.5, places=6)

        # Verify Stage 3A + Stage 3D report fusion (punct_only ablation MUST NOT falsely trigger Type A!)
        from vla_diag_layer3.report_builder import merge_stage3a_and_3d_reports

        fused = merge_stage3a_and_3d_reports(
            stage3a_report=rep,
            stage3d_reports=[],
            manifest_v2_sha256="sha-test",
            paradigm_by_model={"TestVLA": "flow_matching"},
        )
        self.assertEqual(fused["manifest_v2_sha256"], "sha-test")
        self.assertEqual(fused["model_io_contracts_ref"], "artifacts/model_io_contracts.json")
        by_op = {a["operator"]: a for a in fused["attributions"]}
        self.assertEqual(by_op["action_delay"]["final_attribution_tag"], "Type A")
        self.assertEqual(by_op["proprio_dropout_hold"]["final_attribution_tag"], "Type A")
        self.assertEqual(by_op["distractor_instruction"]["final_attribution_tag"], "Pending-3B")

    def test_stage3a_not_affected_and_gate03_nc_verdicts_plus_intact_hooks(self) -> None:
        from vla_diag_layer3.report_builder import merge_stage3a_and_3d_reports
        from vla_diag_layer3.run_stage3a import is_non_consuming_operator

        rows = []
        for task_id in range(10):
            for seed_idx in range(2):
                base = {"model": "pi0.5", "suite": "libero_spatial", "task_id": task_id, "seed_index": seed_idx}
                rows.append({**base, "condition": "clean", "operator": "clean", "severity": "S0", "control_id": "clean", "variant": "clean", "success": True})
                # Robust to distractor_instruction (drop = 5pp < 10pp trigger -> Not-Affected, NOT Pending-3B!)
                rows.append({**base, "condition": "stage3a", "operator": "distractor_instruction", "severity": "S1", "control_id": "3A-1", "variant": "v1_legacy_distractor", "success": not (task_id == 0 and seed_idx == 0)})
                rows.append({**base, "condition": "stage3a", "operator": "distractor_instruction", "severity": "S1", "control_id": "3A-1", "variant": "distractor_normalized", "success": True})
                # Gate 0.3 NC on proprio_dropout_zero -> NC (even if noisy rollouts differed)
                rows.append({**base, "condition": "stage3a", "operator": "proprio_dropout_zero", "severity": "S3", "control_id": "3A-3", "variant": "p100_zero", "success": task_id > 0})
                rows.append({**base, "condition": "stage3a", "operator": "proprio_dropout_hold", "severity": "S3", "control_id": "3A-3", "variant": "p100_clean_hold", "success": True})

        contracts = {
            "pi0.5": {"uses_proprio": False, "uses_language": True},
            "intact_zero": {"uses_proprio": False, "uses_language": False},
        }
        self.assertTrue(is_non_consuming_operator("INTACT-zero-clean", "distractor_instruction", contracts))
        self.assertTrue(is_non_consuming_operator("INTACT-zero-clean", "proprio_dropout_zero", contracts))
        self.assertFalse(is_non_consuming_operator("INTACT-zero-clean", "occlusion", contracts))

        rep = aggregate_jsonl_to_layer3a_report(
            rows,
            manifest_sha256="sha-nc-test",
            n_bootstrap=200,
            model_io_contracts=contracts,
        )
        by_var = {r["variant"]: r for r in rep["records"]}
        self.assertEqual(by_var["distractor_normalized"]["verdict_3a"], "Not-Affected")
        self.assertFalse(by_var["distractor_normalized"]["pass_to_3b"])
        self.assertIsNone(by_var["distractor_normalized"]["r_eng"])
        self.assertEqual(by_var["p100_zero"]["verdict_3a"], "NC")
        self.assertEqual(by_var["p100_clean_hold"]["verdict_3a"], "NC")
        self.assertFalse(by_var["p100_clean_hold"]["pass_to_3b"])

        fused = merge_stage3a_and_3d_reports(
            stage3a_report=rep,
            stage3d_reports=[],
            manifest_v2_sha256="sha-nc-test",
            paradigm_by_model={"pi0.5": "flow_matching"},
        )
        by_op = {a["operator"]: a for a in fused["attributions"]}
        self.assertEqual(by_op["distractor_instruction"]["final_attribution_tag"], "Not-Affected")
        self.assertFalse(by_op["distractor_instruction"]["needs_stage3d"])
        self.assertEqual(by_op["proprio_dropout_zero"]["final_attribution_tag"], "NC")
        self.assertEqual(by_op["proprio_dropout_hold"]["final_attribution_tag"], "NC")
        self.assertFalse(by_op["proprio_dropout_hold"]["needs_stage3d"])

        # Verify Stage3APolicyWrapper forwards set_episode_context & postprocess_executed_action in 3A-2
        class _AutoregPolicy:
            name = "INTACT-zero-mock"
            def __init__(self) -> None:
                self.ctx: dict[str, Any] = {}
                self.observed: list[np.ndarray] = []
            def set_episode_context(self, **kw: Any) -> None:
                self.ctx = dict(kw)
            def reset(self) -> None:
                self.observed.clear()
            def predict_chunk(self, obs: Any) -> np.ndarray:
                return np.full((8, 7), 0.25, dtype=np.float32)
            def postprocess_executed_action(self, action: np.ndarray) -> np.ndarray:
                out = np.asarray(action, dtype=np.float32).copy()
                out[6] = 1.0 if out[6] > 0.0 else -1.0
                self.observed.append(out)
                return out
            def predict(self, obs: Any) -> np.ndarray:
                return self.postprocess_executed_action(self.predict_chunk(obs)[0])
            def close(self) -> None:
                pass

        ap = _AutoregPolicy()
        wrapper = Stage3APolicyWrapper(
            ap,
            Stage3AConfig(control_id="3A-2", variant="delay3_h4_drop_stale", delay_steps=3, replan_horizon=4, queue_mode="drop_stale_head"),
        )
        wrapper.set_episode_context(suite="libero_spatial", task_id=0, task_name="task_a")
        self.assertEqual(ap.ctx["task_name"], "task_a")
        wrapper.reset(episode_seed=7)
        obs = _MockObs(images={}, proprioception={}, language="pick bowl")
        act0 = wrapper.predict(obs)
        self.assertEqual(len(ap.observed), 1)
        self.assertIn(float(act0[6]), (-1.0, 1.0))


if __name__ == "__main__":
    unittest.main()
