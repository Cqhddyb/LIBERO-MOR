from pathlib import Path
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import aspire_binding as b

sys.path.insert(0, str(HERE.parent / "codex-033-rua-aspire"))
import aspire_external as external


class AspireVlaDiagBindingTest(unittest.TestCase):
    def _binding(self, root):
        policy = external.synthetic_policy_root(Path(root) / "policy")
        return b.build_binding(
            policy_root=policy,
            output_root=Path(root) / "runs",
            scene="libero",
            target="spatial-task0",
            runtime_launcher="/tmp/roboevolve-python",
            protocol="direct",
            task={
                "suite": "libero_spatial",
                "task_id": 0,
                "seed_index": 0,
                "init_state_id": 47,
                "sealed_holdout_touched": False,
            },
            policy_id="fixture-aspire",
            requested_keys=["exam/instruction", "exam/frame", "view/front/rgb"],
            available_keys=["exam/instruction", "exam/frame"],
        )

    def test_binding_is_score_free_and_valid(self):
        with tempfile.TemporaryDirectory() as name:
            binding = self._binding(name)
            self.assertTrue(b.validate_binding(binding))
            self.assertFalse(binding["score_boundary"]["native_vla_leaderboard"])
            self.assertEqual(binding["task"]["sealed_holdout_touched"], False)

    def test_sealed_task_is_rejected(self):
        with self.assertRaises(ValueError):
            b.validate_task({
                "suite": "libero_object", "task_id": 7,
                "seed_index": 0, "init_state_id": 0,
                "sealed_holdout_touched": False,
            })

    def test_contract_has_the_required_evidence_boundary(self):
        self.assertIn("behavior/frozen-manifest.sha256", b.REQUIRED_EVIDENCE)
        self.assertIn("strict_replay_digest", b.REQUIRED_EVIDENCE)
        self.assertEqual(b.SCORE_BOUNDARY["physical_trials"], 0)


if __name__ == "__main__":
    unittest.main()
