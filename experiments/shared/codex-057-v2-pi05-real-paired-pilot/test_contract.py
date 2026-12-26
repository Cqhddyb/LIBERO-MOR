import json
import tempfile
import unittest
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from aggregate_paired import aggregate  # noqa: E402


class Codex057ContractTest(unittest.TestCase):
    def test_contract_and_synthetic_pair_are_explicit(self):
        contract = json.loads((HERE / "contract.json").read_text(encoding="utf-8"))
        self.assertEqual(contract["frozen_selection"]["expected_rows"], 6)
        self.assertEqual(contract["score_boundary"]["physical_trials"], 0)
        subset = Path.cwd() / "experiments/shared/codex-054-v2-paired-pilot-current-manifest/subset.json"
        rows = [{"condition": "clean", "execution_valid": True, "success": True, "suite": "libero_spatial", "task_id": 0}]
        for kind in sorted({"motion_blur", "paraphrase", "proprio_sensor_noise", "action_delay", "object_dynamics"}):
            rows.append({"condition": "perturbed", "execution_valid": True, "success": False, "kind": kind, "suite": "libero_spatial", "task_id": 0})
        with tempfile.TemporaryDirectory() as td:
            result_path = Path(td) / "results.jsonl"
            result_path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
            result = aggregate(results=result_path, subset=subset)
        self.assertEqual(result["status"], "awaiting_replay")
        self.assertEqual(result["rows"], 6)
        self.assertEqual(result["success"]["denominator"], 6)
        self.assertEqual(result["strict_state_counts"], {"not_recorded": 6})

    def test_real_evaluator_variant_kind_is_resolved(self):
        subset = Path.cwd() / "experiments/shared/codex-054-v2-paired-pilot-current-manifest/subset.json"
        rows = [{"condition": "clean", "execution_valid": True, "success": True, "suite": "libero_spatial", "task_id": 0}]
        for kind in sorted({"motion_blur", "paraphrase", "proprio_sensor_noise", "action_delay", "object_dynamics"}):
            rows.append({
                "condition": "perturbed",
                "execution_valid": True,
                "success": True,
                "active_task_variant": {"kind": kind},
                "suite": "libero_spatial",
                "task_id": 0,
            })
        with tempfile.TemporaryDirectory() as td:
            result_path = Path(td) / "results.jsonl"
            result_path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
            result = aggregate(results=result_path, subset=subset)
        self.assertEqual(result["perturbed_rows"], 5)
        self.assertEqual(result["success"]["denominator"], 6)
    def test_real_top_level_perturbation_object_is_resolved(self):
        subset = Path.cwd() / "experiments/shared/codex-054-v2-paired-pilot-current-manifest/subset.json"
        rows = [{"condition": "clean", "execution_valid": True, "success": True, "suite": "libero_spatial", "task_id": 0}]
        for kind in sorted({"motion_blur", "paraphrase", "proprio_sensor_noise", "action_delay", "object_dynamics"}):
            rows.append({
                "condition": "perturbed",
                "execution_valid": True,
                "success": True,
                "perturbation": {"type": kind, "severity": "easy"},
                "suite": "libero_spatial",
                "task_id": 0,
            })
        with tempfile.TemporaryDirectory() as td:
            result_path = Path(td) / "results.jsonl"
            result_path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
            result = aggregate(results=result_path, subset=subset)
        self.assertEqual(result["perturbed_rows"], 5)
    def test_subset_hash_is_line_ending_independent(self):
        subset = Path.cwd() / "experiments/shared/codex-054-v2-paired-pilot-current-manifest/subset.json"
        subset_obj = json.loads(subset.read_text(encoding="utf-8"))
        rows = [{"condition": "clean", "execution_valid": True, "success": True, "suite": "libero_spatial", "task_id": 0}]
        for kind in sorted(set(subset_obj["selection"]["operators"])):
            rows.append({"condition": "perturbed", "execution_valid": True, "success": True, "kind": kind, "suite": "libero_spatial", "task_id": 0})
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            results = root / "results.jsonl"
            results.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
            lf = root / "subset_lf.json"
            crlf = root / "subset_crlf.json"
            canonical = json.dumps(subset_obj, indent=2, ensure_ascii=True, sort_keys=False) + "\n"
            lf.write_bytes(canonical.encode("utf-8"))
            crlf.write_bytes(canonical.replace("\n", "\r\n").encode("utf-8"))
            a = aggregate(results=results, subset=lf)
            b = aggregate(results=results, subset=crlf)
        self.assertEqual(a["subset_sha256"], b["subset_sha256"])
        self.assertEqual(a["subset_sha256"], "5f93d604e37b0d5229dedc77fa7e3e7ab4b21109e04537b6dad1f269a66b76e5")
    def test_missing_boolean_state_is_not_zero(self):
        subset = Path.cwd() / "experiments/shared/codex-054-v2-paired-pilot-current-manifest/subset.json"
        rows = [{"condition": "clean", "execution_valid": True, "suite": "libero_spatial", "task_id": 0}]
        for kind in ["motion_blur", "paraphrase", "proprio_sensor_noise", "action_delay", "object_dynamics"]:
            rows.append({"condition": "perturbed", "execution_valid": True, "kind": kind, "suite": "libero_spatial", "task_id": 0})
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "results.jsonl"
            p.write_text("".join(json.dumps(x) + "\n" for x in rows), encoding="utf-8")
            result = aggregate(results=p, subset=subset)
        self.assertEqual(result["success"]["recorded_rows"], 0)
        self.assertIsNone(result["success"]["rate"])


if __name__ == "__main__":
    unittest.main()
