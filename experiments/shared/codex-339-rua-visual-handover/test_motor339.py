"""Exercise the planned crossover on public commitments and synthetic fit seals only."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import motor339 as motor
from motor339 import pin, check_fit, design


class Exposure(unittest.TestCase):
    def test_exposure(self):
        reg = design()
        self.assertEqual(set(reg['donors']),{'1','2'})
        for who in ('1','2'):
            seen = [r for r in motor.q.train.schedule().values() if r['scene'].split('--')[1] == motor.atlas.TARGETS[int(who)]]
            self.assertGreaterEqual(len(seen),2)
            donors = reg['donors'][who]
            self.assertEqual(set(donors),{'ap','ar'})
            for r in donors.values():
                self.assertEqual(r['scene'], motor.scene(int(who),4).id)
                self.assertNotIn(motor.atlas.TARGETS[3-int(who)],r['scene'].split('--'))
            tests = [r for r in reg['requests'].values() if r['target']==who and not r['gate']]
            self.assertEqual({(r['layout'],r['goal']) for r in tests}, {(i,g) for i in (0,2) for g in ('ap','ar')})
            self.assertTrue(all(r['scene']==motor.scene(int(who),3).id for r in tests))
            self.assertEqual(len({r['seed'] for r in tests}),2)
            self.assertEqual(len({r['instruction'] for r in tests}),2)
            gates = [r for r in reg['requests'].values() if r['target']==who and r['gate']]
            self.assertEqual([r['goal'] for r in gates],['ap','ar'])
            self.assertEqual({r['instruction'] for r in tests},{r['instruction'] for r in gates})
            self.assertTrue(all(r['layout']==0 and r['scene']==motor.scene(int(who),4).id for r in gates))

    def test_fit_checks(self):
        plan = design()
        banks = {w:{goal:dict(source=row['key'],sign=-1 if goal=='ap' else 1,
                              weights=pin([w,goal]),fitted=pin([goal,w]),changed=1,prefix=pin(w))
                    for goal,row in bank.items()} for w,bank in plan['donors'].items()}
        doc = dict(plan=pin(plan),banks=banks)
        self.assertEqual(check_fit(doc)['distinct_tapes'],4)
        for kind in ('bank','missing','prefix','bool','unchanged','direction','weights','extra','plan'):
            d = deepcopy(doc)
            b = d['banks']['1']
            if kind=='bank': b['ap']['source'] = d['banks']['2']['ap']['source']
            if kind=='missing': del b['ar']
            if kind=='prefix': b['ar']['prefix'] = pin('other')
            if kind=='bool': b['ar']['sign'] = True
            if kind=='unchanged': b['ap']['changed'] = 0
            if kind=='direction': b['ar']['sign'] = -1
            if kind=='weights': b['ar']['weights'] = 'short'
            if kind=='extra': b['ar']['extra'] = 1
            if kind=='plan': d['plan'] = pin('else')
            with self.subTest(kind=kind), self.assertRaises(ValueError):
                check_fit(d)

    def test_missing_donor(self):
        for who in ('1','2','0'):
            with self.assertRaises(ValueError): motor.parameters(who,[])
