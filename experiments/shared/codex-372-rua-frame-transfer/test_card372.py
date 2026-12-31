"""Exercise the generic reader using the already sealed two-reset pilot."""
import copy
import csv
from itertools import product
from pathlib import Path
import struct
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE),str(HERE.parents[2]/'scripts')]
import vla_diag_rua_execution_card as card
import read372 as a


def sample():
    doc = a.verify(a.lock(),'pilot')
    a.need(a.pin(doc)=='3a9cf01ca634db79ffd81cbdeeba3440c2e3dc362da6fdaa9b3925fc1f92406e','pilot drift')
    rows = doc['records']
    for row in rows:
        row['route'].pop('branch')
    return dict(plan=card.manifest([8,80],a.FIT),trials=rows)


class TestExecutionCard(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = sample()

    def test_roster(self):
        for ids in ([],[8],[8,10],[8,8],[80,8],[True,8],[8,96],[8,57]):
            self.assertRaises(ValueError,card.manifest,ids,a.FIT)
        self.assertRaises(ValueError,card.manifest,[8,80],None)

    def test_projection(self):
        d = self.doc
        plan,seal = a.pin(d['plan']),a.pin(d)
        c,rows = card.report(d,plan,seal)
        self.assertEqual(c['resets'],2)
        self.assertEqual(c['requests'],4)
        self.assertEqual(c['episodes'],16)
        self.assertEqual([c['both_roles'][k] for k in a.MODES],[2,0,0,0])
        self.assertEqual([c['arms'][k]['strict'] for k in a.MODES],[4,0,0,0])
        self.assertEqual(c['contrasts']['both']['lost'],4)
        self.assertEqual(c['contrasts']['interaction'],[4,4])
        self.assertEqual(c['changed_on_first_step'],8)
        files = card.products(c,rows)
        self.assertEqual(len(list(csv.DictReader(files['episodes.csv'].decode().splitlines()))),16)
        self.assertNotIn(b'<script',files['report.html'])
        self.assertRaises(ValueError,card.report,d,'f'*64,seal)
        self.assertRaises(ValueError,card.report,d,plan,'f'*64)

    def test_bad_receipts_even_with_new_seal(self):
        def recheck(fn):
            doc = copy.deepcopy(self.doc)
            fn(doc['trials'])
            self.assertRaises(ValueError,card.report,doc,a.pin(doc['plan']),a.pin(doc))
        recheck(lambda r:r.pop())
        recheck(lambda r:r.reverse())
        recheck(lambda r:r[0].update(strict=True))
        recheck(lambda r:r[1]['route'].update(observed_um=0))
        recheck(lambda r:r[1].update(x_um=0))
        recheck(lambda r:r[1].update(replay_ns=0))
        recheck(lambda r:r[1].update(replayed=r[0]['replayed']))
        recheck(lambda r:r[2]['route'].update(changed=[89,90]))
        recheck(lambda r:r[2]['route'].update(proposal='b'*64))
        for field in ('prefix','states90'):
            def prefix(r):
                r[2]['step'][field]='c'*64
                r[2]['replayed']=a.receipt(r[2])
            recheck(prefix)

    def test_direction_and_strict(self):
        outcomes = [(False,False,-99999),(False,True,-20001),(False,True,20001),
                    (False,True,20000),(False,True,-20000),(True,True,-10000)]
        self.assertEqual([card.stage(*args) for args in outcomes],
                         ['untouched','short','overshoot','other_gate','other_gate','strict'])

    def test_balanced_contrasts(self):
        for bits in product((False,True),repeat=4):
            c,m,a1,b = bits
            d = card.contrasts([[v] for v in bits])
            self.assertEqual(d['missing_effect'],[m-c+b-a1,2])
            self.assertEqual(d['attenuation_effect'],[a1-c+b-m,2])
            self.assertEqual(d['interaction'],[b-m-a1+c,1])
        move = card.transition([True,False],[False,True])
        self.assertEqual([move['gained'],move['lost'],move['delta']],[1,1,0])
        self.assertRaises(ValueError,card.transition,[None],[False])

    def test_private_writes(self):
        u = struct.pack('<7f',0.5,0.,-0.,0.,0.,0.,-1.)
        v = struct.pack('<f',0.25)+u[4:]
        result = card.inspect_actions('combined',u*280,u*90+v*100+u*90)
        self.assertEqual(result['changed'],list(range(90,190)))
        self.assertEqual(result['prefix'],a.sha(u*90))
        self.assertRaises(ValueError,card.inspect_actions,'missing_x',u*280,u*90+v*100+u*90)


if __name__=='__main__':
    unittest.main()
