from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import audit_controls487 as a
from audit_controls487 import c


def fixture(task, case):
    atoms = [str(int(v))*40 for v in c.expected(task,case)]
    return dict(atoms=atoms,native=str(int(case=='full_a'))*40,contact='0'*40,trace='a'*64,drift_um=1,
                a=c.trace_summary([case=='full_a']*40),b=c.trace_summary([case=='full_b']*40),
                correct_tail=True, terminal_matches=True)


class Endpoint(unittest.TestCase):
    def test_exact_windows(self):
        for i in range(41):
            for j in range(i,41):
                for length in (1,10,19,20):
                    bits = [i<=t<i+10 or j<=t<j+length for t in range(40)]
                    self.assertEqual(c.trace_summary(bits),a.window({k for k,v in enumerate(bits) if v}))
        with self.assertRaises(ValueError):
            a.frames('0'*39)

    def test_truth_table(self):
        for task in (c.OVEN,c.PLATES):
            for name in c.CASES:
                row = fixture(task,name)
                self.assertEqual(a.review(task,name,row),(True,True,False))
                if name=='full_b':
                    self.assertTrue(row['b']['strict'])
                    self.assertFalse(row['a']['strict'])
                    self.assertEqual(row['native'],'0'*40)
                for key, wrong in [('correct_tail',False),('terminal_matches',False),('native','1'*40 if name!='full_a' else '0'*40)]:
                    with self.assertRaises(ValueError):
                        a.review(task,name,dict(row,**{key:wrong}))

    def test_terminal_is_not_first(self):
        row = fixture(c.OVEN,'full_b')
        row['contact'] = '0'*39+'1'
        with self.assertRaises(ValueError):
            a.review(c.OVEN,'full_b',row)
        row['b']['strict'] = row['terminal_matches'] = False
        self.assertEqual(a.review(c.OVEN,'full_b',row),(True,False,True))
        self.assertTrue(row['b']['strict20'])

    def test_partition_and_receipt(self):
        ids = c.schedule('pilot')+c.schedule('remaining')
        self.assertEqual(len(ids),len(set(ids)))
        self.assertEqual(len(ids),10)
        doc = dict(phase='pilot', grant=c.pin('pilot'), rows=[])
        for j, (task,i) in enumerate(c.schedule('pilot')):
            doc['rows'].append(dict(task=task, slot=i, handover=str(j)*64,
                                    sensor={k:dict(raw=True,detected=True,advanced=False) for k in (c.WHITE,c.YELLOW)},
                                    cases={k:fixture(task,k) for k in c.CASES}))
        self.assertTrue(all(k['terminal_matches']==5 for k in a.audit(doc,'pilot').values()))
        changed = deepcopy(doc)
        changed['rows'][0]['sensor'][c.WHITE]['advanced'] = True
        with self.assertRaises(ValueError):
            a.audit(changed,'pilot')
        doc['rows'].pop()
        with self.assertRaises(ValueError):
            a.audit(doc,'pilot')
