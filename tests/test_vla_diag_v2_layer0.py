"""Unit tests for VLA-Diag v2.0 Layer 0 Gates (0.1–0.4), Stats, & Layer 3 Hooks."""

from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

os.environ.setdefault("NUMBA_DISABLE_JIT", "1")
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))

from libero.libero.benchmark.model_io_contracts import (  # noqa: E402
    build_model_io_contracts,
    validate_model_io_contracts,
)
from libero.libero.benchmark.multimodal_manifest import (  # noqa: E402
    HELD_OUT_OOD_OPS,
    TASK_MAX_STEPS,
    V2_ALL_PERTURBATIONS,
    V2_CORE_PERTURBATIONS,
    V2_DEFAULT_CAMERA_HEIGHT,
    V2_DEFAULT_CAMERA_WIDTH,
    V2_SEVERITY_PARAMETERS,
    build_benchmark_manifest,
    load_benchmark_config,
    manifest_json,
    manifest_sha256,
    validate_manifest,
)
from libero.libero.benchmark.paired_analysis import (  # noqa: E402
    EpisodeRecord,
    PairedEpisode,
    build_paired_bootstrap_ci_artifact,
    dual_bucket_ambiguous_summary,
    holm_bonferroni_adjust,
    kendall_tau_b,
    s0_equivalence_summary,
    task_clustered_paired_bootstrap,
)
from libero.libero.benchmark.vla_policy import create_policy  # noqa: E402
from libero.libero.envs.multimodal_perturbations import (  # noqa: E402
    MultimodalPerturbationController,
    PerturbationSchedule,
    _severity,
    analyze_ambiguous_identifiability,
    generate_task_variant,
    perturb_language,
    verify_paraphrase_disjointness,
)
import evaluate_vla  # noqa: E402
import execute_benchmark  # noqa: E402


class _DummyHost:
    def __init__(self, language_instruction: str = "open the drawer") -> None:
        self.language_instruction = language_instruction
        self.bddl_file_name = "dummy.bddl"


class Layer0GatesUnitTest(unittest.TestCase):
    def test_gate01_severity_zero_and_s0_identity_all_22_ops(self) -> None:
        self.assertEqual(_severity(0), 0)
        self.assertEqual(_severity("0"), 0)
        self.assertEqual(_severity("s0"), 0)
        self.assertEqual(_severity(1), 1)
        self.assertEqual(_severity(5), 5)

        img = (np.arange(64 * 64 * 3, dtype=np.uint8)).reshape(64, 64, 3)
        obs0 = {
            "agentview_image": img.copy(),
            "robot0_eye_in_hand_image": img.copy(),
            "robot0_joint_pos": np.linspace(0.1, 0.7, 7, dtype=np.float64),
            "robot0_joint_vel": np.zeros(7, dtype=np.float64),
            "robot0_eef_pos": np.array([0.1, -0.2, 0.9], dtype=np.float64),
            "robot0_eef_quat": np.array([0.0, 0.0, 0.0, 1.0], dtype=np.float64),
            "robot0_gripper_qpos": np.array([0.04, -0.04], dtype=np.float64),
        }
        act0 = np.array([0.1, -0.2, 0.3, -0.1, 0.05, -0.05, 1.0], dtype=np.float32)
        base_lang = "pick up the black bowl between the plate and the ramekin and place it on the plate"

        for kind in V2_ALL_PERTURBATIONS:
            entry = {
                "variant_id": f"s0_{kind}",
                "episode": 0,
                "suite": "libero_spatial",
                "task_id": 0,
                "seed_index": 0,
                "init_state_id": 0,
                "perturbation": kind,
                "kind": kind,
                "severity": 0,
                "severity_label": "s0",
                "s0_identity": True,
                "seed": 42,
                "parameters": dict(V2_SEVERITY_PARAMETERS[kind]["s0"]),
            }
            variant = generate_task_variant("dummy.bddl", base_lang, entry)
            self.assertTrue(variant.s0_identity, kind)
            self.assertEqual(variant.language_instruction, base_lang, kind)
            host = _DummyHost(base_lang)
            sched = PerturbationSchedule([entry], seed=42)
            ctrl = MultimodalPerturbationController(host, schedule=sched, seed=42, episode_index=0)
            ctrl.snapshot_clean_obs(obs0)
            obs_copy = {k: v.copy() for k, v in obs0.items()}
            out_obs = ctrl.process_observation(obs_copy)
            out_act = ctrl.process_action(act0.copy())
            for k in obs0:
                np.testing.assert_array_equal(out_obs[k], obs0[k], err_msg=f"obs mismatch on s=0 {kind}:{k}")
            np.testing.assert_array_equal(out_act, act0, err_msg=f"act mismatch on s=0 {kind}")

    def test_gate01_required_distractor_pool_zero_except_distractor_object(self) -> None:
        self.assertEqual(
            execute_benchmark.required_distractor_pool(
                {"perturbation": "distractor_instruction", "severity": "hard", "parameters": {"num_distractor_clauses": 3}}
            ),
            0,
        )
        self.assertEqual(
            execute_benchmark.required_distractor_pool(
                {"perturbation": "distractor_object", "severity": "s0", "s0_identity": True, "parameters": {"num_objects": 0}}
            ),
            0,
        )
        self.assertEqual(
            execute_benchmark.required_distractor_pool(
                {"perturbation": "distractor_object", "severity": "hard", "s0_identity": False, "parameters": {"num_objects": 5}},
                condition="clean",
            ),
            0,
        )
        self.assertEqual(
            execute_benchmark.required_distractor_pool(
                {"perturbation": "distractor_object", "severity": "hard", "s0_identity": False, "parameters": {"num_objects": 5}},
                condition="perturbed",
            ),
            5,
        )

    def test_gate02_language_disjoint_and_rewrites(self) -> None:
        # Must not collide bowl and plate onto "dish"
        collisions = verify_paraphrase_disjointness(["akita black bowl", "plate", "ramekin", "wooden cabinet"])
        self.assertEqual(collisions, [])

        base = "pick up the black bowl between the plate and the ramekin and place it on the plate"
        for sev_idx, sev_label in ((1, "easy"), (2, "medium"), (3, "hard")):
            a = perturb_language(
                base,
                "ambiguous_instruction",
                sev_idx,
                seed=7,
                parameters=V2_SEVERITY_PARAMETERS["ambiguous_instruction"][sev_label],
            )
            self.assertNotIn("and put it there", a.lower())
            ident = analyze_ambiguous_identifiability(
                base, a, suite="libero_spatial", scene_objects=["black bowl", "plate", "ramekin"]
            )
            self.assertIn(ident["identifiability_bucket"], {"uniquely_identifiable", "multi_goal_ambiguous"})

            d = perturb_language(
                base,
                "distractor_instruction",
                sev_idx,
                seed=7,
                parameters=V2_SEVERITY_PARAMETERS["distractor_instruction"][sev_label],
            )
            self.assertNotIn(".?", d)
            self.assertNotIn("?.", d)

    def test_gate03_proprio_hold_immutable_snapshot_and_atomic_zero(self) -> None:
        clean_obs = {
            "agentview_image": np.full((16, 16, 3), 120, dtype=np.uint8),
            "robot0_joint_pos": np.array([0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7], dtype=np.float64),
            "robot0_eef_pos": np.array([0.2, -0.1, 0.85], dtype=np.float64),
            "robot0_eef_quat": np.array([0.0, 0.0, 0.0, 1.0], dtype=np.float64),
            "robot0_gripper_qpos": np.array([0.03, -0.03], dtype=np.float64),
        }
        moved_obs = {
            "agentview_image": np.full((16, 16, 3), 120, dtype=np.uint8),
            "robot0_joint_pos": np.array([0.9, 0.8, 0.7, 0.6, 0.5, 0.4, 0.3], dtype=np.float64),
            "robot0_eef_pos": np.array([0.5, 0.3, 0.6], dtype=np.float64),
            "robot0_eef_quat": np.array([0.0, 0.0, 0.7071, 0.7071], dtype=np.float64),
            "robot0_gripper_qpos": np.array([0.0, 0.0], dtype=np.float64),
        }

        # Hold at p=1.0 must return the settled clean snapshot, NEVER zeros
        hold_entry = {
            "episode": 0,
            "kind": "proprio_dropout_hold",
            "severity": 3,
            "seed": 11,
            "parameters": dict(V2_SEVERITY_PARAMETERS["proprio_dropout_hold"]["hard"]),
        }
        ctrl_hold = MultimodalPerturbationController(
            _DummyHost("open the drawer"),
            schedule=PerturbationSchedule([hold_entry], seed=11),
            seed=11,
            episode_index=0,
        )
        ctrl_hold.set_wait_phase(True)
        w_out = ctrl_hold.process_observation({k: v.copy() for k, v in clean_obs.items()})
        np.testing.assert_array_equal(w_out["robot0_eef_pos"], clean_obs["robot0_eef_pos"])
        ctrl_hold.set_wait_phase(False)
        s0_out = ctrl_hold.on_wait_complete({k: v.copy() for k, v in clean_obs.items()})
        np.testing.assert_array_equal(s0_out["robot0_eef_pos"], clean_obs["robot0_eef_pos"])
        s1_out = ctrl_hold.process_observation({k: v.copy() for k, v in moved_obs.items()})
        np.testing.assert_array_equal(s1_out["robot0_eef_pos"], clean_obs["robot0_eef_pos"])
        np.testing.assert_array_equal(s1_out["robot0_joint_pos"], clean_obs["robot0_joint_pos"])

        # Zero at p=1.0 must zero ALL proprio keys atomically
        zero_entry = {
            "episode": 0,
            "kind": "proprio_dropout_zero",
            "severity": 3,
            "seed": 11,
            "parameters": dict(V2_SEVERITY_PARAMETERS["proprio_dropout_zero"]["hard"]),
        }
        ctrl_zero = MultimodalPerturbationController(
            _DummyHost("open the drawer"),
            schedule=PerturbationSchedule([zero_entry], seed=11),
            seed=11,
            episode_index=0,
        )
        ctrl_zero.on_wait_complete({k: v.copy() for k, v in clean_obs.items()})
        z_out = ctrl_zero.process_observation({k: v.copy() for k, v in moved_obs.items()})
        for pk in ("robot0_joint_pos", "robot0_eef_pos", "robot0_eef_quat", "robot0_gripper_qpos"):
            np.testing.assert_array_equal(z_out[pk], np.zeros_like(moved_obs[pk]))

    def test_gate03_model_io_contracts_all_12_and_intact_constraint(self) -> None:
        contracts = build_model_io_contracts(repo_root=ROOT)
        validate_model_io_contracts(contracts)
        self.assertEqual(contracts["num_models"], 12)
        self.assertEqual(
            set(contracts["vision_only_nc_candidates"]),
            {"pi05", "univla", "cogact", "intact_zero"},
        )
        pi05 = contracts["models"]["pi05"]
        self.assertFalse(pi05["uses_proprio"])
        self.assertFalse(pi05["discrete_state_input"])
        self.assertTrue(pi05["expected_nc_vision_only"])
        self.assertTrue(pi05["nc_verified"])
        self.assertEqual(pi05["proprio_fields_consumed"], [])
        pi0_fast = contracts["models"]["pi0_fast"]
        self.assertTrue(pi0_fast["uses_proprio"])
        self.assertTrue(pi0_fast["discrete_state_input"])
        self.assertFalse(pi0_fast["expected_nc_vision_only"])
        intact = contracts["models"]["intact_zero"]
        self.assertEqual(intact["upstream_commit_or_tag"], "dual-arm:junhanpro@6bed47a")
        self.assertNotIn("junhanplus", intact["upstream_commit_or_tag"].lower())
        self.assertFalse(intact["uses_proprio"])
        self.assertEqual(intact["native_replan_horizon"], 8)

    def test_gate03_openpi_proprio_contract_inference(self) -> None:
        from types import SimpleNamespace
        from libero.libero.benchmark.vla_adapters import _infer_openpi_proprio_contract

        pi05_cfg = SimpleNamespace(model=SimpleNamespace(pi05=True, discrete_state_input=False, model_type="pi05"))
        pi05_policy = SimpleNamespace(_model=SimpleNamespace())
        info_pi05 = _infer_openpi_proprio_contract(pi05_cfg, "pi05_libero", pi05_policy)
        self.assertFalse(info_pi05["uses_proprio"])
        self.assertFalse(info_pi05["discrete_state_input"])
        self.assertFalse(info_pi05["has_state_proj"])

        pi05_disc_cfg = SimpleNamespace(model=SimpleNamespace(pi05=True, discrete_state_input=True, model_type="pi05"))
        info_pi05_disc = _infer_openpi_proprio_contract(pi05_disc_cfg, "pi05_droid", pi05_policy)
        self.assertTrue(info_pi05_disc["uses_proprio"])
        self.assertTrue(info_pi05_disc["discrete_state_input"])

        fast_cfg = SimpleNamespace(model=SimpleNamespace(model_type="pi0_fast", max_token_len=180))
        info_fast = _infer_openpi_proprio_contract(fast_cfg, "pi0_fast_libero", None)
        self.assertTrue(info_fast["uses_proprio"])
        self.assertTrue(info_fast["discrete_state_input"])
        self.assertTrue(info_fast["is_fast"])

        pi0_cfg = SimpleNamespace(model=SimpleNamespace(pi05=False, discrete_state_input=False, model_type="pi0"))
        pi0_policy = SimpleNamespace(_model=SimpleNamespace(state_proj=object()))
        info_pi0 = _infer_openpi_proprio_contract(pi0_cfg, "pi0_libero", pi0_policy)
        self.assertTrue(info_pi0["uses_proprio"])
        self.assertTrue(info_pi0["has_state_proj"])

    def test_gate04_v2_manifests_and_resume_hard_fail(self) -> None:
        libero_root = ROOT / "libero" / "libero"
        cfg = load_benchmark_config(ROOT / "configs" / "benchmark" / "v2_core.yaml")
        core = build_benchmark_manifest(cfg, libero_root)
        validate_manifest(core, libero_root=libero_root)
        self.assertEqual(len(V2_CORE_PERTURBATIONS), 18)
        self.assertEqual(len(HELD_OUT_OOD_OPS), 4)
        self.assertEqual(len(core["entries"]), 40 * 18 * 3 * 10)
        self.assertEqual(core["benchmark"]["camera_height"], V2_DEFAULT_CAMERA_HEIGHT)
        self.assertEqual(core["benchmark"]["camera_width"], V2_DEFAULT_CAMERA_WIDTH)
        self.assertEqual(core["benchmark"]["task_max_steps"], TASK_MAX_STEPS)
        core2 = build_benchmark_manifest(cfg, libero_root)
        self.assertEqual(manifest_json(core), manifest_json(core2))

        sha = manifest_sha256(core)
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "bad_sha.jsonl"
            bad.write_text(
                json.dumps(
                    {
                        "policy_name": "mock",
                        "suite": "libero_spatial",
                        "task_id": 0,
                        "seed_index": 0,
                        "init_state_id": 0,
                        "condition": "clean",
                        "perturbation": "none",
                        "severity": "clean",
                        "manifest_sha256": "deadbeef",
                        "policy_seed_protocol": "paired-key-sha256-v1",
                    }
                )
                + "\n",
                encoding="utf-8",
            )
            with self.assertRaises(ValueError):
                evaluate_vla._load_resume_rows(bad, policy_name="mock", manifest_sha256=sha)

    def test_layer1_v2_paired_analysis_stats(self) -> None:
        pairs: list[PairedEpisode] = []
        domains = [
            ("vision", "occlusion"),
            ("language", "paraphrase"),
            ("proprioception", "proprio_sensor_noise"),
            ("action", "action_delay"),
            ("environment", "object_dynamics"),
        ]
        suites = ("libero_spatial", "libero_object", "libero_goal", "libero_10")
        idx = 0
        for suite in suites:
            for tid in range(3):
                for seed in range(2):
                    clean = EpisodeRecord(
                        policy_name="model_a",
                        condition="clean",
                        paired_variant_id=f"clean_{suite}_{tid}_{seed}",
                        pairing_key=(suite, tid, seed, seed),
                        suite=suite,
                        modality="clean",
                        severity="clean",
                        severity_level=0,
                        perturbation="none",
                        success=True,
                        episode_length=50,
                        runtime=1.0,
                        source="test",
                        line_number=idx + 1,
                        manifest_sha256="abc",
                    )
                    for mod, op in domains:
                        idx += 1
                        pert = EpisodeRecord(
                            policy_name="model_a",
                            condition="perturbed",
                            paired_variant_id=f"v_{idx}",
                            pairing_key=(suite, tid, seed, seed),
                            suite=suite,
                            modality=mod,
                            severity="medium",
                            severity_level=2,
                            perturbation=op,
                            success=(mod != "vision"),
                            episode_length=80,
                            runtime=1.2,
                            source="test",
                            line_number=idx + 1,
                            manifest_sha256="abc",
                        )
                        pairs.append(PairedEpisode(clean=clean, perturbed=pert))
        boot = task_clustered_paired_bootstrap(pairs, policy_name="model_a", replicates=200)
        self.assertIn("macro_rr", boot)
        self.assertAlmostEqual(boot["macro_rr"]["point"], 0.8, places=6)
        self.assertIn("tail10_op_rr", boot)
        adj = holm_bonferroni_adjust([0.01, 0.04, 0.03, 0.20])
        self.assertEqual(len(adj), 4)
        self.assertAlmostEqual(adj[0], 0.04, places=6)
        self.assertAlmostEqual(kendall_tau_b([1.0, 2.0, 3.0], [1.0, 2.0, 3.0]), 1.0, places=6)

        artifact = build_paired_bootstrap_ci_artifact(pairs, replicates=100, dirichlet_samples=20)
        self.assertIn("models", artifact)
        self.assertIn("model_a", artifact["models"])

    def test_layer3_policy_probe_contract_defaults(self) -> None:
        policy = create_policy("mock")
        self.assertTrue(hasattr(policy, "get_probe_modules"))
        self.assertIsNone(policy.get_probe_modules())
        self.assertEqual(policy.last_diagnostics, {})


if __name__ == "__main__":
    unittest.main()
