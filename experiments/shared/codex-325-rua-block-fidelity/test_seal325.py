"""The portable reader must match the exact original 3.10 host digest."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parent))
import verify325 as v


class Signed(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan,cls.rows,cls.report = [v.read(v.HERE/k) for k in ['plan.json.gz','receipts.json.gz','card.json']]

    def test_original_seal(self):
        self.assertEqual(v.pin(v.verify(self.plan,self.rows,self.report)),v.HOST)
        self.assertEqual(v.ordered([1.,2.**-53,2.**-53]),1.)

    def test_changed_input_rejected(self):
        bad = deepcopy(self.report)
        bad['results']['q7']['errors']['10']['squared'] += 1e-12
        self.assertRaises(ValueError,v.verify,self.plan,self.rows,bad)
        self.assertRaises(ValueError,v.verify,self.plan,self.rows[:-1],self.report)

    def test_never_replace_unexplained_values(self):
        output = v.original.check(self.plan,self.rows)
        for field in ('squared','changed_ticks'):
            bad = deepcopy(output)
            bad['results']['q7']['errors']['10'][field] += 1
            with patch.object(v.original,'check',return_value=bad):
                self.assertRaises(ValueError,v.verify,self.plan,self.rows,self.report)


if __name__=='__main__':
    unittest.main()
