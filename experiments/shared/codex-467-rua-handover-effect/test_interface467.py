"""Offline entry validation. No real actuator data, processes, resets, or replay."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest
from tempfile import TemporaryDirectory

sys.path.insert(0,str(Path(__file__).resolve().parent))
import interface467 as interface
from interface467 import cli,core,d,digest


class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cat = cli.catalog('pairs')
        cls.plans = {k:cls.plan(k) for k in 'KLA'}
        cls.proof = d.read(core.HERE/'results.json')

    @classmethod
    def plan(cls,name,ids=None,skill='motor',chunk=20):
        return d.h.freeze(cls.cat,ids or ['400-52','400-56'],digest(name),digest(skill),digest('test'),chunk)

    def test_external_pin(self):
        self.assertRaises(ValueError,interface.check_plan,self.cat,self.plans,digest('unrelated'))
        self.assertEqual(list(interface.check_plan(self.cat,self.plans,digest(self.plans))),['400-52','400-56'])

    def test_wrong_identity(self):
        for plan in (self.plans['K'],self.plan('A',skill='other'),self.plan('A',chunk=10),
                     self.plan('A',ids=['400-52'])):
            changed = dict(self.plans,A=plan)
            self.assertRaises(ValueError,interface.check_plan,self.cat,changed,digest(changed))

    def test_bad_native_pin_early(self):
        changed = deepcopy(self.plans)
        changed['L']['registration']['jobs'][0]['key'] = digest('new')
        self.assertRaises(ValueError,interface.check_plan,self.cat,changed,digest(changed))
        self.assertRaises(ValueError,interface.evaluate,self.cat,self.plans,digest(self.plans),{},digest({}),None)

    def test_seal_mismatch_before_io(self):
        bundle = dict.fromkeys('KLA',{})
        self.assertRaises(ValueError,interface.evaluate,self.cat,self.plans,digest(self.plans),bundle,digest({}),None)

    def test_archive(self):
        doc = interface.card(self.proof)
        self.assertFalse(doc['certified'])
        text = cli.text_card(doc)
        for val in ('rescued 15/15','rescued 0/16','harmed 0/16','harmed n/a','Qwen3-VL','confirmed within 20 ticks 4/16'):
            self.assertIn(val,text)
        invalid = deepcopy(self.proof)
        invalid['summary']['stall']['rescued'] += 1
        self.assertRaises(ValueError,interface.card,invalid)

    def test_no_score_transfer(self):
        item = dict(version=interface.VERSION,starts=1,requests=2,prior_executions=6,summary={})
        doc = interface.card(item)
        self.assertFalse(doc['example'])
        self.assertNotIn('Qwen3',interface.text_card(doc))
        self.assertNotIn('handover',cli.CLI_HOSTS)

    def test_no_overwrite(self):
        with TemporaryDirectory() as tmp:
            p = Path(tmp)/'new.json'
            interface.card(self.proof,p)
            self.assertEqual(self.proof,d.read(p))
            self.assertRaises(FileExistsError,interface.card,self.proof,p)


if __name__=='__main__':
    unittest.main()
