import copy
import importlib.util
import json
from pathlib import Path
import unittest

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("rsi_transfer_admission", HERE / "rsi_transfer_admission.py")
mod = importlib.util.module_from_spec(spec)
assert spec.loader is not None
spec.loader.exec_module(mod)


def manifest_text():
    return b"sha256  skills/grasp.py\nsha256  lessons/grasp.md\n"


def base(*, phase="direct_exam"):
    md = manifest_text()
    md_hash = mod.bytes_digest(md)
    snapshot = {
        "read_only": True,
        "manifest_sha256": md_hash,
        "root_paths": ["skills", "lessons"],
        "file_count": 2,
    }
    if phase == "playground":
        workspace = {
            "workspace_id": "pg-w0",
            "fresh": False,
            "source_workspace_id": None,
            "reset_allowed": True,
            "skill_write_allowed": True,
        }
        request = {
            "run_id": "pg-r0",
            "phase": phase,
            "task": {"suite": "robodojo", "task_id": 0, "name": "stack_blocks"},
            "seed": 0,
            "condition": "clean",
        }
        return dict(request=request, workspace=workspace, frozen_manifest=None,
                    frozen_snapshot=None, events=[{"op": "skill_write", "write": True,
                    "path": "skills/grasp.py"}], declaration={"kind": "done", "declared": True},
                    score_eligible=False)
    workspace = {
        "workspace_id": "exam-w1",
        "source_workspace_id": "pg-w0",
        "fresh": True,
        "reset_allowed": False,
        "skill_write_allowed": False,
    }
    request = {
        "run_id": "exam-r1",
        "phase": phase,
        "task": {"suite": "robodojo", "task_id": 0, "name": "stack_blocks"},
        "seed": 0,
        "condition": "clean",
        "source_playground_id": "pg-r0",
        "source_exam_id": "exam-r0" if phase == "transfer_exam" else None,
        "source_frozen_manifest_sha256": md_hash,
    }
    if phase == "direct_exam":
        request.pop("source_exam_id")
    events = [
        {"op": "knowledge_read", "path": "skills/grasp.py", "manifest_sha256": md_hash},
        {"op": "observation_read"},
        {"op": "action", "path": "trace/0001.json"},
    ]
    return dict(request=request, workspace=workspace, frozen_manifest=md,
                frozen_snapshot=snapshot, events=events,
                declaration={"kind": "done", "declared": True}, score_eligible=True)


class TransferAdmissionTest(unittest.TestCase):
    def test_playground_is_development_only_and_allows_writes(self):
        receipt = mod.build_admission(**base(phase="playground"))
        self.assertEqual(receipt["status"], "development_only")
        self.assertFalse(receipt["admission"]["score_eligible_candidate"])
        mod.validate_receipt(receipt)

    def test_direct_exam_requires_fresh_workspace_and_freeze(self):
        receipt = mod.build_admission(**base(phase="direct_exam"))
        self.assertEqual(receipt["status"], "ready_for_independent_checker")
        self.assertTrue(receipt["knowledge"]["frozen"])
        self.assertEqual(receipt["knowledge"]["manifest_sha256"],
                         mod.bytes_digest(manifest_text()))
        mod.validate_receipt(receipt)

    def test_transfer_rejects_snapshot_drift(self):
        request = base(phase="transfer_exam")
        request["request"]["source_frozen_manifest_sha256"] = "0" * 64
        with self.assertRaisesRegex(mod.AdmissionError, "source frozen manifest drift"):
            mod.build_admission(**request)

    def test_exam_rejects_write_and_reset(self):
        fixture = base(phase="direct_exam")
        fixture["events"] = [
            {"op": "reset"},
            {"op": "skill_write", "write": True, "path": "skills/new.py"},
        ]
        with self.assertRaisesRegex(mod.AdmissionError, "forbidden lifecycle operation"):
            mod.build_admission(**fixture)

    def test_exam_rejects_mismatched_read_snapshot(self):
        fixture = base(phase="direct_exam")
        fixture["events"] = [{"op": "knowledge_read", "path": "lessons/x.md",
                              "manifest_sha256": "1" * 64}]
        with self.assertRaisesRegex(mod.AdmissionError, "mismatched digest"):
            mod.build_admission(**fixture)

    def test_sealed_libero_task_is_fail_closed(self):
        fixture = base(phase="direct_exam")
        fixture["request"]["task"] = {"suite": "libero_object", "task_id": 7,
                                       "name": "sealed"}
        with self.assertRaisesRegex(mod.AdmissionError, "sealed"):
            mod.build_admission(**fixture)


class InventoryTest(unittest.TestCase):
    def test_robodojo_inventory_is_catalog_only(self):
        inv_spec = importlib.util.spec_from_file_location(
            "task_inventory", HERE / "task_inventory.py")
        inv = importlib.util.module_from_spec(inv_spec)
        assert inv_spec.loader is not None
        inv_spec.loader.exec_module(inv)
        path = HERE / "manifest_robodojo42_rsi_v1.json"
        data = json.loads(path.read_text())
        self.assertEqual(data["task_count"], 42)
        self.assertTrue(inv.validate_inventory(data))
        self.assertTrue(all(row["score_status"] == "not_run" for row in data["tasks"]))

    def test_inventory_digest_is_fail_closed(self):
        inv_spec = importlib.util.spec_from_file_location(
            "task_inventory", HERE / "task_inventory.py")
        inv = importlib.util.module_from_spec(inv_spec)
        assert inv_spec.loader is not None
        inv_spec.loader.exec_module(inv)
        data = json.loads((HERE / "manifest_robodojo42_rsi_v1.json").read_text())
        data["tasks"][0]["score_status"] = "success"
        with self.assertRaisesRegex(inv.InventoryError, "score|manifest_sha256"):
            inv.validate_inventory(data)


if __name__ == "__main__":
    unittest.main()
