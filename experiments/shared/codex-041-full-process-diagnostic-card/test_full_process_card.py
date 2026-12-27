from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import full_process_card as c


SHA_A = "a" * 64
SHA_B = "b" * 64
SHA_C = "c" * 64


def episode(*, episode_id, status="scored", split="clean", condition="clean", strict=True,
            strict20=True, relaxed=True, weak_success=False, weak_success_reasons=None,
            timing_available=True, is_ood=False, axes=None, seen_status="seen"):
    return {
        "episode_id": episode_id,
        "suite": "libero_spatial",
        "task_id": "task0",
        "split": split,
        "condition": condition,
        "status": status,
        "strict": strict if status == "scored" else None,
        "strict20": strict20 if status == "scored" else None,
        "relaxed": relaxed if status == "scored" else None,
        "weak_success": weak_success if status == "scored" else None,
        "weak_success_reasons": weak_success_reasons or [],
        "events": {
            "route": 4,
            "first_grasp": 8,
            "transport": 18,
            "release": 30,
            "drop": None,
            "regrasp": None,
            "recovery": None,
            "terminal_hold": 31,
        } if status == "scored" else {name: None for name in c.EVENTS},
        "timing": {
            "available": timing_available,
            "wall_s": 2.0 if timing_available else None,
            "sim_s": 1.0 if timing_available else None,
            "policy_wait_s": 0.5 if timing_available else None,
            "p50_latency_ms": 20.0 if timing_available else None,
            "p95_latency_ms": 40.0 if timing_available else None,
            "rtf": 0.5 if timing_available else None,
        },
        "ood": {
            "is_ood": is_ood,
            "axes": axes or [],
            "seen_status": seen_status,
        },
        "provenance": {
            "trajectory_sha256": SHA_A,
            "checker_sha256": SHA_B,
            "manifest_sha256": SHA_C,
            "replay_sha256": None,
        },
    }


class FullProcessCardTest(unittest.TestCase):
    def identity(self):
        return {
            "model": "fixture-model",
            "backend": "native-vla",
            "run_id": "run-1",
            "native_vla_leaderboard": True,
            "official_aspire_score_claimed": False,
            "sealed_holdout_touched": False,
        }

    def test_builds_separate_denominators_and_process_events(self):
        rows = [
            episode(episode_id="e0"),
            episode(episode_id="e1", strict=False, strict20=None, relaxed=True,
                    weak_success=True, weak_success_reasons=["multi_attempt_recovered"],
                    split="ood", condition="heldout-object", is_ood=True,
                    axes=["object"], seen_status="held_out"),
            episode(episode_id="e2", status="NC"),
            episode(episode_id="e3", status="not_run"),
        ]
        card = c.build_card(rows, identity=self.identity(), manifest_task_keys=["libero_spatial::task0"])
        self.assertEqual(card["status_counts"], {"NC": 1, "invalid": 0, "not_run": 1, "scored": 2})
        self.assertEqual(card["outcomes"]["strict"]["denominator"], 2)
        self.assertEqual(card["outcomes"]["strict20"]["denominator"], 1)
        self.assertEqual(card["outcomes"]["strict20"]["numerator"], 1)
        self.assertEqual(card["process_events"]["first_grasp"]["denominator"], 2)
        self.assertEqual(card["ood"]["by_axis"]["object"]["episodes"], 1)
        self.assertTrue(c.validate_card(card))

    def test_nc_cannot_be_converted_to_zero(self):
        row = episode(episode_id="nc", status="NC")
        with self.assertRaises(c.CardError):
            bad = dict(row)
            bad["strict"] = False
            c.validate_episode(bad)

    def test_unobserved_events_and_absent_nc_hashes(self):
        nc = episode(episode_id="nc", status="NC", timing_available=False)
        nc["provenance"].update(trajectory_sha256=None, checker_sha256=None)
        e = episode(episode_id="a")
        eligible = {name: ["a"] for name in c.EVENTS}
        eligible["drop"] = []
        card = c.build_card([e, nc], identity=self.identity(), event_eligibility=eligible)
        self.assertIsNone(card["process_events"]["drop"]["rate"])
        self.assertEqual(card["process_events"]["regrasp"]["rate"], 0)
        eligible["release"] = []
        with self.assertRaises(c.CardError):
            c.build_card([e], identity=self.identity(), event_eligibility=eligible)
        with self.assertRaises(c.CardError):
            c.validate_episode(dict(e, provenance=nc["provenance"]))

    def test_missing_timing_is_explicit_not_imputed(self):
        row = episode(episode_id="e0", timing_available=False)
        card = c.build_card([row], identity=self.identity())
        self.assertEqual(card["timing"]["available_episodes"], 0)
        self.assertIsNone(card["timing"]["wall_s"]["p50"])

    def test_sealed_holdout_and_card_digest_are_fail_closed(self):
        with self.assertRaises(c.CardError):
            bad_identity = self.identity()
            bad_identity["sealed_holdout_touched"] = True
            c.build_card([episode(episode_id="e0")], identity=bad_identity)
        card = c.build_card([episode(episode_id="e0")], identity=self.identity())
        bad = dict(card)
        bad["outcomes"] = dict(card["outcomes"])
        with self.assertRaises(c.CardError):
            bad["outcomes"]["strict"] = {"numerator": 0, "denominator": 1, "rate": 0.0}
            c.validate_card(bad)


if __name__ == "__main__":
    unittest.main()
