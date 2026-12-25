from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import agent_worker as worker


class WorkerGpuGate(unittest.TestCase):
    def test_nvidia_smi_na_is_allowed_only_with_clean_process_and_memory_checks(self):
        self.assertTrue(worker.gpu_idle("0", "[N/A]", ""))
        self.assertTrue(worker.gpu_idle("0", "0", ""))
        self.assertTrue(worker.gpu_idle("0", "[N/A]", "[N/A]"))
        self.assertFalse(worker.gpu_idle("0", "[N/A]", "1234"))
        self.assertFalse(worker.gpu_idle("100", "[N/A]", ""))
        self.assertFalse(worker.gpu_idle("0", "4", ""))


if __name__ == "__main__":
    unittest.main()
