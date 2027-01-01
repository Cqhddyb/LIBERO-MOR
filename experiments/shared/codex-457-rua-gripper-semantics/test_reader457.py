"""Receipt-only tests. No execution of the stored commands."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import reader457 as r


class Reader(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = r.read(r.HERE/'plan.json')
        cls.data = r.opened()

    def test_summary_reconstructed(self):
        summary = r.compare(self.plan,self.data)
        self.assertEqual(r.canonical(summary),r.canonical(r.read(r.HERE/'summary.json')))
        self.assertEqual((summary['starts'],summary['source_runs'],summary['treatments'],summary['aliased_nearest3']),
                         (1,5,10,5))

    def test_no_missing_duplicate_or_swapped_unit(self):
        units = self.data['units']
        for bad in (units[:-1],units+[units[0]],list(reversed(units)),[units[1],*units[1:]]):
            self.assertRaises(ValueError,r.compare,self.plan,dict(self.data,units=bad))

    def test_first_interval_not_exact_tick(self):
        blocks = [{'state':x} for x in range(28)]
        self.assertIsNone(r.interval('state',blocks,blocks))
        new = deepcopy(blocks)
        new[7]['state'] = 19
        self.assertEqual(r.interval('state',new,blocks),[71,80])

    def test_tamper_in_motion_or_replay(self):
        for field,key in [('motion','commands'),('motion','raw'),('motion','states'),('replay','attested')]:
            bad = deepcopy(self.data)
            bad['units'][0][field][key] = '1'*64
            self.assertRaises(ValueError,r.compare,self.plan,bad)

    def test_arm_drift_even_on_resealed_blocks(self):
        bad = deepcopy(self.data)
        unit = bad['units'][2]
        unit['blocks'][0]['axes'] = 'a'*64
        unit['replay']['attested'] = r.digest([r.digest(unit['motion']),unit['blocks']])
        self.assertRaisesRegex(ValueError,'arm bytes',r.compare,self.plan,bad)


if __name__=='__main__':
    unittest.main()
