import copy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import aspire_profile as p


class AspireProfile(unittest.TestCase):
    def test_self_test(self):
        result = p.self_test()
        self.assertEqual(result["status"], "passed")
        self.assertTrue(result["exam"]["revise_rejected"])
        self.assertEqual(result["playground"]["control_steps"], 24)
        self.assertEqual(result["new_physical_trials"], 0)

    def test_exam_rejects_practice_operations(self):
        session = p.Session(phase="exam", seed=3, instruction="Place pudding in the basket.",
                            executor=p.FixtureExecutor(), skills={})
        for request in (
            {"op": "revise", "segment": "x", "actions": [{"kind": "wait", "target": "scene", "steps": 1}]},
            {"op": "repeat"},
        ):
            with self.assertRaises(ValueError):
                session.request(request)

    def test_untrusted_program_is_rejected(self):
        session = p.Session(phase="playground", seed=4, instruction="Place pudding in the basket.",
                            executor=p.FixtureExecutor(), skills={})
        with self.assertRaises(ValueError):
            session.request({"op": "append", "segment": "x", "actions": [], "python": "open('x')"})
        with self.assertRaises(ValueError):
            session.request({"op": "append", "segment": "x", "actions": [
                {"kind": "python", "target": "scene", "steps": 1}]})

    def test_receipt_is_content_bound(self):
        session = p.Session(phase="exam", seed=5, instruction="Place pudding in the basket.",
                            executor=p.FixtureExecutor(), skills={})
        session.request({"op": "append", "segment": "x", "actions": [
            {"kind": "pick", "target": "pudding", "steps": 2},
            {"kind": "move", "target": "basket", "steps": 2},
            {"kind": "place", "target": "basket", "steps": 2},
        ]})
        session.request({"op": "done"})
        receipt = session.receipt()
        self.assertTrue(p.verify(receipt, instruction=session.instruction))
        altered = copy.deepcopy(receipt)
        altered["program"][0]["actions"][0]["steps"] = 3
        with self.assertRaises(ValueError):
            p.verify(altered, instruction=session.instruction)

    def test_append_is_incremental_but_revision_replays(self):
        session = p.Session(phase="playground", seed=6, instruction="Place pudding in the basket.",
                            executor=p.FixtureExecutor(), skills={})
        session.request({"op": "append", "segment": "pick", "actions": [
            {"kind": "pick", "target": "pudding", "steps": 2},
            {"kind": "move", "target": "basket", "steps": 2},
        ]})
        session.request({"op": "append", "segment": "place", "actions": [
            {"kind": "place", "target": "basket", "steps": 2},
        ]})
        self.assertEqual(session.executor.charged_steps, 6)
        self.assertEqual(session.events[1]["segments"], ["place"])
        session.request({"op": "revise", "segment": "place", "actions": [
            {"kind": "place", "target": "basket", "steps": 2},
        ]})
        self.assertEqual(session.executor.charged_steps, 12)
        self.assertEqual(session.events[2]["segments"], ["pick", "place"])


if __name__ == "__main__":
    unittest.main()
