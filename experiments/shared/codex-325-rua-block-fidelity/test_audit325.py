"""Synthetic tapes and public pilot events only; no simulator or new measurements."""
from copy import deepcopy
from itertools import product
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import audit325 as audit
from audit325 import study, card, originals, pin


def no_change():
    return [dict(mode=m,code=c,index=i,commands=list(originals()[i]['physical']['commands']),
                 error=[dict(changed_ticks=0,changed_values=0,first=None,max_abs=0.,squared=0.) for _ in range(2)])
            for m,c,i in audit.conditions()]


class Offline(unittest.TestCase):
    def test_null_and_cancellation(self):
        rows = list(product([False,True],repeat=4))
        r = study.paired(rows)
        self.assertEqual(r['effects']['AB'],dict(net=0,loss=4,gain=4))
        self.assertEqual(len(r['patterns']),16)
        self.assertIsNone(study.paired([])['rates']['00'])
        self.assertEqual(study.paired([(False,True,True,False)])['interaction_count'],-2)
        with self.assertRaises(ValueError):
            study.paired([(True,True,False,1)])

    def test_grid(self):
        grid = card.grid(originals())
        cases = {code:deepcopy(grid) for code in study.ORDER}
        r = study.compare(cases)['outcomes']
        self.assertEqual(r['strict']['correct_then_wait_wrong_then_retry']['patterns'],{'0000':2,'1111':14})
        self.assertEqual(r['witnessed']['fixed_goal']['required']['passed']['00'],4)
        grid2 = cases['01']
        key = next(k for k in grid2 if k[1]!=k[2] and grid2[k]['both']['strict'])
        grid2[key]['both']['strict'] = False
        r = study.compare(cases)['outcomes']['strict']
        self.assertEqual(r['correct_then_wait_wrong_then_retry']['effects']['B']['loss'],1)
        self.assertEqual(r['by_start']['ready']['passed']['01'],8)
        self.assertEqual(r['fixed_goal']['required']['effects']['B']['loss'],1)
        for v in grid2[key].values():
            v['start'] = 'unconfirmed'
        with self.assertRaises(ValueError):
            study.compare(cases)
        del grid2[key]
        with self.assertRaises(ValueError):
            study.compare(cases)

    def test_all_aliases(self):
        plan,_ = audit.schedule(no_change())
        self.assertEqual(plan['jobs'],[])
        self.assertEqual(audit.check(plan,[])['original_aliases'],192)
        for key in ('version','protocol','parent'):
            with self.assertRaises(ValueError):
                audit.check(dict(plan,**{key:pin(False)}),[])

    def test_invalid_assignment(self):
        items = no_change()
        for broken in (items[1:],items[::-1],items+[items[0]]):
            with self.assertRaises(ValueError):
                audit.schedule(broken)
        def rejects(mutator):
            data = deepcopy(items)
            mutator(data)
            with self.assertRaises(ValueError):
                audit.schedule(data)
        rejects(lambda data:data[0].update(index=True))
        rejects(lambda data:data[0]['error'][0].update(changed_values=1))
        rejects(lambda data:data[0]['commands'].__setitem__(0,pin('new prefix')))
        rejects(lambda data:data[0]['commands'].__setitem__(1,pin('idle changed')))
        rejects(lambda data:data[32]['commands'].__setitem__(1,pin('A changed')))
        rejects(lambda data:data[66]['commands'].__setitem__(1,pin('B affected A')))

    def test_unique_treatments(self):
        data = deepcopy(no_change())
        for j in (32,64):
            data[j]['commands'][2] = pin('different B')
            data[j]['error'][1].update(changed_ticks=1,changed_values=1,max_abs=0.001,first=280,squared=1e-6)
        plan,lookup = audit.schedule(data)
        self.assertEqual(len(plan['jobs']),1)
        self.assertEqual(lookup['q127','11',0]['ref'],lookup['q127','01',0]['ref'])
        with self.assertRaises(ValueError):
            audit.check(plan,[])
        data[64]['error'][1]['first'] = 100
        with self.assertRaises(ValueError):
            audit.schedule(data)

    def test_prefix(self):
        d = originals()[0]['physical']
        for key in ('events','states','commands','ends'):
            new = deepcopy(d)
            new[key][1] = None
            audit.same_before(d,new,1)
            with self.assertRaises(ValueError):
                audit.same_before(d,new,2)


if __name__=='__main__':
    unittest.main()
