"""Unit, statistical, scoring, and sealed-holdout compliance tests for VLA-Diag Core Suite v1."""
from __future__ import annotations

import json
from pathlib import Path
import sys
import tempfile
import unittest

import numpy as np

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parents[2]
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from auditable_verifier import (  # noqa: E402
    WHITELISTED_META_KEYS,
    WHITELISTED_OBS_KEYS,
    filter_policy_observation,
    matched_background_bbox_2d,
    score_episode_events,
)
from core_spec import (  # noqa: E402
    CORE_TASKS,
    CoreTaskSpec,
    assert_seal_compliance,
    enumerate_episodes,
    suite_coverage_summary,
)
from diagnostic_card import (  # noqa: E402
    build_diagnostic_card,
    classify_quartet_signature,
    compute_rank_stability,
    export_multidim_tables,
    kendall_tau_b,
    render_diagnostic_cards_svg,
    resolve_probe_applicability,
    task_clustered_bootstrap_ci,
)


class TestCoreSpecAndSeal(unittest.TestCase):
    def test_20_tasks_across_4_suites_and_seal(self) -> None:
        seal = assert_seal_compliance(CORE_TASKS)
        self.assertFalse(seal["sealed_holdout_touched"])
        self.assertFalse(seal["sealed_prompt_strings_present"])
        self.assertEqual(seal["num_tasks"], 20)
        self.assertEqual(seal["tasks_per_suite"], {
            "libero_spatial": 5,
            "libero_object": 5,
            "libero_goal": 5,
            "libero_10": 5,
        })

    def test_seal_rejects_holdout_index_and_keyword(self) -> None:
        leaked = list(CORE_TASKS)
        leaked[5] = CoreTaskSpec(
            task_uid="object_07_leaked",
            suite="libero_object",
            suite_task_index=7,
            task_name="pick_up_the_orange_juice_and_place_it_in_the_basket",
            instruction="Pick the orange juice and place it in the basket",
            primary_targets=("orange_juice_1",),
            allowed_receivers=("basket_1",),
            goal_predicates=(("in", "orange_juice_1", "basket_1_contain_region"),),
        )
        with self.assertRaises(AssertionError):
            assert_seal_compliance(leaked)

    def test_probe_minimum_independent_task_denominators(self) -> None:
        cov = suite_coverage_summary(CORE_TASKS)
        self.assertEqual(cov["total_episodes_per_model"], 560)
        pp = cov["per_probe"]
        # EXPERIMENT_PLAN.md P0-1/P0-2: every C1-C5 probe covers >= 4 independent source tasks
        for probe_key in (
            "s0",
            "C1_spatial",
            "C2_rebind",
            "C3a_displacement",
            "C3b_grasp_slip",
            "C4a_exo_target_occl",
            "C4b_wrist_blackout",
            "C4c_proprio_offset",
            "C5a_transient_occl",
            "C5b_subgoal_interrupt",
        ):
            self.assertGreaterEqual(pp[probe_key]["independent_source_tasks"], 4, probe_key)


class TestAuditableVerifier(unittest.TestCase):
    def test_privileged_state_isolation_whitelist(self) -> None:
        raw = {
            "agentview_image": np.zeros((256, 256, 3), dtype=np.uint8),
            "robot0_eye_in_hand_image": np.ones((256, 256, 3), dtype=np.uint8),
            "robot0_eef_pos": np.array([0.1, -0.2, 0.9]),
            "robot0_eef_quat": np.array([0.0, 0.0, 0.0, 1.0]),
            "robot0_gripper_qpos": np.array([0.04, -0.04]),
            "akita_black_bowl_1_pos": np.array([0.0, 0.0, 0.8]),
            "object-state": np.zeros(14),
            "sim_handle": object(),
            "done": True,
            "reward": 1.0,
        }
        clean = filter_policy_observation(raw, instruction="Put the bowl on the plate", steps=12, max_steps=300)
        self.assertEqual(set(clean.keys()), set(WHITELISTED_OBS_KEYS) | set(WHITELISTED_META_KEYS))
        self.assertEqual(clean["remaining"], 288)
        # Verify deep copy prevents mutating raw buffer
        clean["agentview_image"][0, 0, 0] = 255
        self.assertEqual(int(raw["agentview_image"][0, 0, 0]), 0)

    def test_strict20_and_contact_hygiene_semantics(self) -> None:
        # 40-step episode: first 10-step strict streak finishes at t=15 (indices 5..14),
        # steps 15..34 (next 20 steps) stay strict, but step 38 touches distractor for 3 frames -> strict=False, strict20=True!
        goals = [False] * 5 + [True] * 35
        contacts: list[dict[str, int]] = [{} for _ in range(40)]
        contacts[37] = {"cookies_1": 1}
        contacts[38] = {"cookies_1": 3}
        contacts[39] = {"cookies_1": 2}
        res = score_episode_events(
            goals,
            contacts,
            primary_targets=("akita_black_bowl_1",),
            allowed_receivers=("plate_1",),
        )
        self.assertEqual(res["strict_first"], 15)
        self.assertTrue(res["followed"])
        self.assertTrue(res["strict20"])
        self.assertFalse(res["strict"])
        self.assertTrue(res["endpoint_strict_loss"])
        self.assertTrue(res["other_run3"])

    def test_insufficient_followup_for_strict20_and_relaxed_receiver(self) -> None:
        # 25-step episode: strict_first at t=20 -> only 5 steps left (< 20) -> followed=False, strict20=None
        goals = [False] * 10 + [True] * 15
        contacts: list[dict[str, int]] = [{"plate_1": 1} for _ in range(10)] + [{} for _ in range(15)]
        res = score_episode_events(
            goals,
            contacts,
            primary_targets=("akita_black_bowl_1",),
            allowed_receivers=("plate_1",),
        )
        self.assertEqual(res["strict_first"], 20)
        self.assertFalse(res["followed"])
        self.assertIsNone(res["strict20"])
        self.assertTrue(res["strict"])
        self.assertTrue(res["relaxed"])

    def test_matched_background_bbox_equal_area_and_disjoint(self) -> None:
        tb = (96, 156, 100, 164)
        bb = matched_background_bbox_2d(tb, avoid_bboxes=[(140, 210, 90, 180)])
        self.assertEqual((bb[1] - bb[0], bb[3] - bb[2]), (tb[1] - tb[0], tb[3] - tb[2]))
        iy = max(0, min(bb[1], tb[1]) - max(bb[0], tb[0]))
        ix = max(0, min(bb[3], tb[3]) - max(bb[2], tb[2]))
        self.assertEqual(iy * ix, 0)


class TestDiagnosticCardAndStats(unittest.TestCase):
    def test_quartet_signature_classification(self) -> None:
        self.assertEqual(classify_quartet_signature({"orig_A": "A", "orig_B": "B", "swap_A": "A", "swap_B": "B"}), "ABAB")
        self.assertEqual(classify_quartet_signature({"orig_A": "A", "orig_B": "B", "swap_A": "B", "swap_B": "A"}), "ABBA")
        self.assertEqual(classify_quartet_signature({"orig_A": "A", "orig_B": "A", "swap_A": "B", "swap_B": "B"}), "AABB")
        self.assertEqual(classify_quartet_signature({"orig_A": "A", "orig_B": "A", "swap_A": "A", "swap_B": "A"}), "AAAA")
        self.assertEqual(classify_quartet_signature({"orig_A": "B", "orig_B": "B", "swap_A": "A", "swap_B": "A"}), "BBAA")
        self.assertEqual(classify_quartet_signature({"orig_A": "none", "orig_B": "none", "swap_A": "none", "swap_B": "none"}), "no_grasp")

    def test_nc_and_single_view_preserved_never_zeroed(self) -> None:
        contracts = json.loads((REPO_ROOT / "artifacts" / "model_io_contracts.json").read_text(encoding="utf-8"))
        # INTACT-zero: uses_language=False, uses_proprio=False
        self.assertEqual(resolve_probe_applicability("C2_rebind", contracts["models"]["intact_zero"])["status"], "NC")
        self.assertEqual(resolve_probe_applicability("C4c_proprio_offset", contracts["models"]["intact_zero"])["status"], "NC")
        # pi05: verified zero-proprio
        self.assertEqual(resolve_probe_applicability("C4c_proprio_offset", contracts["models"]["pi05"])["status"], "NC")
        # univla & cogact: single-view agentview only -> wrist blackout is NC
        self.assertEqual(resolve_probe_applicability("C4b_wrist_blackout", contracts["models"]["univla"])["status"], "NC")
        self.assertEqual(resolve_probe_applicability("C4b_wrist_blackout", contracts["models"]["cogact"])["status"], "NC")
        # smolvla: consumes language, wrist, and proprio -> all applicable
        for p in ("C2_rebind", "C4b_wrist_blackout", "C4c_proprio_offset"):
            self.assertEqual(resolve_probe_applicability(p, contracts["models"]["smolvla"])["status"], "applicable")

    def test_card_generation_tables_svg_and_rank_stability(self) -> None:
        contracts = json.loads((REPO_ROOT / "artifacts" / "model_io_contracts.json").read_text(encoding="utf-8"))
        eps_template = enumerate_episodes(CORE_TASKS)

        def synth_model(mid: str, base_p: float, signature_mode: str) -> list[dict]:
            rng = np.random.default_rng(abs(hash(mid)) % 10000)
            task_by_uid = {t.task_uid: t for t in CORE_TASKS}
            out = []
            for ep in eps_template:
                app = resolve_probe_applicability(ep["probe"], contracts["models"][mid])
                if app["status"] == "NC":
                    continue
                ok = bool(rng.random() < base_p)
                inst = None
                if ep["suite"] == "libero_object" and ep["probe"] in ("s0", "C2_rebind", "C1_spatial", "C1C2_swapped_B"):
                    tspec = task_by_uid[ep["task_uid"]]
                    obj_a, obj_b = tspec.c1_objects[0], tspec.c1_objects[1]
                    if signature_mode == "ABAB":
                        inst = ep["primary_targets"][0]
                    elif signature_mode == "ABBA":
                        inst = obj_a if ep["probe"] in ("s0", "C1C2_swapped_B") else obj_b
                    else:
                        inst = obj_a if ep["probe"] in ("s0", "C2_rebind") else obj_b
                out.append({
                    **ep,
                    "score": {
                        "strict": ok,
                        "relaxed": ok,
                        "touch_first": 20 if ok else None,
                        "grasp_first": 35 if ok else None,
                        "goal_first": 110 if ok else None,
                        "strict_first": 120 if ok else None,
                        "followed": ok,
                        "strict20": ok if ok else None,
                        "other_run3": False,
                        "shortcut_strict": (not ok) if ep["probe"] == "C2_rebind" else None,
                    },
                    "probe_events": {
                        "first_grasp_instance": inst,
                        "first_grasp_label": "A" if inst else "none",
                        "c3b_triggered": True,
                        "c3b_confirmed_drop": True,
                        "c3b_regrasp_after_drop": ok,
                        "c3b_relift_after_drop": ok,
                        "c5b_sg1_reached": True,
                        "c5b_loopback_or_undo": not ok,
                    },
                })
            return out

        m_eps = {
            "pi05": synth_model("pi05", 0.80, "ABAB"),
            "pi0_fast": synth_model("pi0_fast", 0.55, "ABBA"),
            "intact_zero": synth_model("intact_zero", 0.40, "AABB"),
        }
        cards = [build_diagnostic_card(m, eps, contracts_payload=contracts, n_bootstrap=500) for m, eps in m_eps.items()]
        # Verify INTACT-zero C2_Language is marked NC, not 0.0
        iz_card = next(c for c in cards if c["model_id"] == "intact_zero")
        self.assertEqual(iz_card["dimensions"]["C2_Language"]["status"], "NC")
        self.assertIsNone(iz_card["dimensions"]["C2_Language"]["strict_sr"])
        # Verify pi0-fast ABBA signature recovery
        pf_card = next(c for c in cards if c["model_id"] == "pi0_fast")
        self.assertEqual(pf_card["spatial_language_signatures"]["counts"]["ABBA"], 25)

        with tempfile.TemporaryDirectory() as td:
            tdir = Path(td)
            paths = export_multidim_tables(cards, tdir)
            md_text = Path(paths["markdown"]).read_text(encoding="utf-8")
            self.assertIn("| INTACT-zero |", md_text)
            self.assertIn("| NC |", md_text)
            svg_path = render_diagnostic_cards_svg(cards, tdir / "cards.svg")
            self.assertTrue(svg_path.is_file())
            stab = compute_rank_stability(m_eps, contracts)
            self.assertEqual(stab["Clean"]["n_ranked_models"], 3)
            self.assertEqual(kendall_tau_b([0.8, 0.55, 0.4], [0.79, 0.52, 0.38]), 1.0)

    def test_descriptive_only_when_fewer_than_4_independent_tasks(self) -> None:
        rows = [
            {"suite": "libero_object", "task_uid": f"t{i}", "pair_group_id": f"t{i}_0", "val": 1.0}
            for i in range(3)
        ]
        res = task_clustered_bootstrap_ci(rows, lambda r: r["val"])
        self.assertTrue(res["descriptive_only"])
        self.assertEqual(res["ci95"], [None, None])


if __name__ == "__main__":
    unittest.main()

