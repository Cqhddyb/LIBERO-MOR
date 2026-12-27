import json
import tempfile
import unittest
from pathlib import Path

import stage8b_same_provenance_recheck as r


class Stage8BSameProvenanceTests(unittest.TestCase):
    def _copy_inputs(self, root: Path):
        source = Path(__file__).resolve().parents[1] / "stage8b-prefix-complete"
        bootstrap = Path(__file__).resolve().parents[1] / "stage8-smolvla-onmanifold-bootstrap"
        paths = {}
        for label, name, parent in [
            ("inputs", "inputs_2026-12-24.json", source),
            ("training", "training_2026-12-24.json", source),
            ("sensitivity", "sensitivity.json", source),
            ("partial_replay", "partial_replay.json", source),
            ("collection", "bootstrap_collection_summary.json", bootstrap),
        ]:
            dest = root / name
            dest.write_bytes((parent / name).read_bytes())
            paths[label] = dest
        return paths

    def _inventory(self, root: Path, paths, *, gates=None):
        labels = ["inputs", "training", "sensitivity", "partial_replay", "collection"]
        inventory = {
            "schema": "stage8b-host-inventory-v1",
            "audit_date": "2026-12-27",
            "node": "5090-15",
            "hostname": "test-host",
            "gpu_all_idle": False,
            "source_files": [
                {
                    "label": label,
                    "remote_path": f"/remote/{paths[label].name}",
                    "sha256": r.file_sha256(paths[label]),
                    "bytes": paths[label].stat().st_size,
                }
                for label in labels
            ],
            "gates": gates or {
                "pool_payloads_present": False,
                "base_checkpoint_present": False,
                "simulator_runtime_present": False,
                "holdout_isolation_verified": True,
                "formal_gate_passed": False,
            },
        }
        inv = root / "inventory.json"
        inv.write_text(json.dumps(inventory), encoding="utf-8")
        return inv

    def test_fresh_inventory_keeps_run_blocked_without_payloads(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            paths = self._copy_inputs(root)
            inventory = self._inventory(root, paths)
            receipt = r.recheck(
                inputs_path=paths["inputs"], training_path=paths["training"],
                collection_path=paths["collection"], sensitivity_path=paths["sensitivity"],
                replay_path=paths["partial_replay"], remote_inventory_path=inventory,
            )
            r.validate_receipt(receipt)
            self.assertEqual(receipt["status"], "blocked_same_provenance_inputs")
            self.assertFalse(receipt["run_authorized"])
            self.assertIn("pool_payloads_present", receipt["missing_unlocks"])
            self.assertFalse(receipt["substitute_inputs_used"])

    def test_all_gates_are_required_for_authorization(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            paths = self._copy_inputs(root)
            gates = {
                "pool_payloads_present": True,
                "base_checkpoint_present": True,
                "simulator_runtime_present": True,
                "holdout_isolation_verified": True,
                "formal_gate_passed": True,
            }
            inventory = self._inventory(root, paths, gates=gates)
            receipt = r.recheck(
                inputs_path=paths["inputs"], training_path=paths["training"],
                collection_path=paths["collection"], sensitivity_path=paths["sensitivity"],
                replay_path=paths["partial_replay"], remote_inventory_path=inventory,
            )
            self.assertEqual(receipt["status"], "passed_same_provenance")
            self.assertTrue(receipt["run_authorized"])

    def test_hash_mismatch_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            paths = self._copy_inputs(root)
            inventory = self._inventory(root, paths)
            data = json.loads(inventory.read_text())
            data["source_files"][0]["sha256"] = "0" * 64
            inventory.write_text(json.dumps(data), encoding="utf-8")
            receipt = r.recheck(
                inputs_path=paths["inputs"], training_path=paths["training"],
                collection_path=paths["collection"], sensitivity_path=paths["sensitivity"],
                replay_path=paths["partial_replay"], remote_inventory_path=inventory,
            )
            self.assertIn("remote/local hash mismatch: inputs", receipt["errors"])
            self.assertFalse(receipt["run_authorized"])


if __name__ == "__main__":
    unittest.main()

