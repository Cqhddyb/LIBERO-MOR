import hashlib
import json
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from aspire_to_card import build_episode  # noqa: E402


def sha(tag: str) -> str:
    return hashlib.sha256(tag.encode()).hexdigest()


def host():
    return {
        "trace_sha256": sha("trace"),
        "manifest_sha256": sha("manifest"),
        "trace": {"events": [{"op": "done"}]},
        "score_boundary": {"official_score_claimed": False},
    }


def identity():
    return {
        "episode_id": "aspire-direct-A1-seed0",
        "suite": "rua_aspire",
        "task_id": "supermarket:A1",
        "split": "id",
        "condition": "direct",
        "ood": {"is_ood": False, "axes": [], "seen_status": "seen"},
    }


def checker(*, replay: bool):
    return {
        "admitted": replay,
        "strict": True,
        "strict20": True,
        "relaxed": True,
        "weak_success": True,
        "weak_success_reasons": ["multi_attempt_recovered"],
        "events": {"route": 1, "first_grasp": 4, "transport": 8, "release": 12, "drop": None, "regrasp": None, "recovery": 10, "terminal_hold": 32},
        "timing": {"available": True, "wall_s": 4.0, "sim_s": 3.2, "policy_wait_s": 0.7, "p50_latency_ms": 120.0, "p95_latency_ms": 220.0, "rtf": 0.8},
        "checker_sha256": sha("checker"),
        "replay_sha256": sha("replay") if replay else None,
    }


class AspireCardBridgeTest(unittest.TestCase):
    def test_scored_requires_replay_and_preserves_checker_fields(self):
        row = build_episode(host=host(), checker=checker(replay=True), identity=identity())
        self.assertEqual(row["status"], "scored")
        self.assertTrue(row["strict20"])
        self.assertEqual(row["weak_success_reasons"], ["multi_attempt_recovered"])
        self.assertEqual(row["provenance"]["replay_sha256"], sha("replay"))

    def test_missing_replay_becomes_not_run_and_nulls_outcomes(self):
        row = build_episode(host=host(), checker=checker(replay=False), identity=identity())
        self.assertEqual(row["status"], "not_run")
        self.assertIsNone(row["strict"])
        self.assertIsNone(row["strict20"])
        self.assertIsNone(row["relaxed"])
        self.assertIsNone(row["weak_success"])
        self.assertEqual(row["weak_success_reasons"], [])

    def test_official_score_claim_is_rejected(self):
        value = host()
        value["score_boundary"] = {"official_score_claimed": True}
        with self.assertRaises(ValueError):
            build_episode(host=value, checker=checker(replay=True), identity=identity())


if __name__ == "__main__":
    unittest.main()
