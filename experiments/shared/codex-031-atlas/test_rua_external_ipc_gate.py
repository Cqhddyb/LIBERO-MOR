import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import agent_protocol as wire
import rua_external_ipc_gate as gate


class ExternalIpcGate(unittest.TestCase):
    def test_runtime_executable_preserves_path_spelling(self):
        with tempfile.TemporaryDirectory() as name:
            path = Path(name) / "runtime-python"
            path.write_bytes(b"runtime")
            self.assertEqual(gate.runtime_executable(path), path.absolute())

    def test_worker_environment_preserves_runtime_loader_paths(self):
        env = gate.worker_environment({
            "PATH": "/bin",
            "HOME": "/home/test",
            "LANG": "C.UTF-8",
            "PYTHONPATH": "/runtime/deps",
            "LD_LIBRARY_PATH": "/runtime/lib",
            "CUDA_VISIBLE_DEVICES": "7",
        })
        self.assertEqual(env["PYTHONPATH"], "/runtime/deps")
        self.assertEqual(env["LD_LIBRARY_PATH"], "/runtime/lib")
        self.assertNotIn("CUDA_VISIBLE_DEVICES", env)
        self.assertEqual(env["HF_HUB_OFFLINE"], "1")

    def receipt(self):
        rows = []
        for index, stage in enumerate((0, 1, 2, 3, 0)):
            packet = wire.synthetic(stage)
            reply = {"query": wire.digest(packet), "response": f"{index + 1:064x}",
                     "choice": wire.parse(stage, ("PUDDING", "PLATE", "RETRY", "DONE")[stage]),
                     "tokens": 2, "ms": 1.0}
            rows.append({"call_id": f"ipc:{index}", "stage": stage, "query": reply["query"],
                         "choice": reply["choice"], "response": reply["response"],
                         "tokens": reply["tokens"], "worker_ms": reply["ms"], "host_ms": 2.0})
        rows[-1]["response"] = rows[0]["response"]
        usage = {"by_source": {"policy": [{
            "call_id": row["call_id"], "source": "policy", "prompt_sha256": row["query"],
            "response_sha256": row["response"], "tokens": row["tokens"],
            "latency_ms": row["worker_ms"]} for row in rows]}}
        return {"protocol": gate.PROTOCOL, "official_compatibility": False,
                "physical_trials": 0, "model_scores": 0,
                "worker_info": {"policy": wire.PIN, "prompts": wire.instructions_pin(),
                                "torch": "test", "transformers": "test", "dtype": "bfloat16",
                                "device": "test-device", "decoder": "greedy_sdpa", "warmups": 2},
                "rows": rows, "model_usage": usage, "stderr": {"bytes": 0, "sha256": "0" * 64}}

    def test_receipt_verifies(self):
        self.assertTrue(gate.verify(self.receipt()))

    def test_modified_choice_rejected(self):
        receipt = self.receipt()
        receipt["rows"][0]["choice"] = "CHEESE"
        with self.assertRaises(ValueError):
            gate.verify(receipt)

    def test_cli_receipt_is_canonical(self):
        receipt = self.receipt()
        with tempfile.TemporaryDirectory() as name:
            path = Path(name) / "receipt.json"
            path.write_bytes(gate.encode(receipt) + b"\n")
            raw = path.read_bytes()
            self.assertEqual(gate.encode(json.loads(raw)) + b"\n", raw)


if __name__ == "__main__":
    unittest.main()
