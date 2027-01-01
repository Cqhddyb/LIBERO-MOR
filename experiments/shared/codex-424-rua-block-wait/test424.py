"""Small exact clock oracles and original public protocol/receipt tests, no policies."""
from copy import deepcopy
from itertools import product
from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[2]/'scripts'))
import vla_diag_rua_block_wait as w


def examples():
    record = dict(wall_ns=190_000_000,wait_ns=110_000_000,sim_us=200_000)
    tr = dict(camera=dict(ns=10),blocks=[dict(upper_ns=m*1_000_000,skill_ns=s*1_000_000,
                    writer='skill' if s else 'direct') for m,s in [(1,2),(51,0),(50,0),(3,3)]])
    return record,tr


def splits(n,cost):
    if n==1:
        yield [cost]
        return
    for x in range(cost+1):
        for tail in splits(n-1,cost-x):
            yield [x]+tail


class Timing(unittest.TestCase):
    def test_all_allocations(self):
        cases = 0
        for n in (1,2,3):
            for waits in product(range(5),repeat=n):
                for budget in (1,2,3):
                    for left in range(8):
                        nums = [sum(v+d>budget for v,d in zip(waits,q)) for q in splits(n,left)]
                        self.assertEqual(w.bounds(waits,sum(waits)+left,budget),[min(nums),max(nums)])
                        cases += 1
        self.assertEqual(cases,3720)

    def test_exact_edge(self):
        self.assertEqual(w.bounds([50,50],100,50),[0,0])
        self.assertEqual(w.bounds([50,50],101,50),[1,1])
        self.assertEqual(w.bounds([50,50],102,50),[1,2])
        for bad in ([],[True],[1.1],[-2],[101]):
            with self.assertRaises(ValueError):
                w.bounds(bad,100,50)

    def test_terminal_is_not_takeover(self):
        r,t = examples()
        row = w.inspect(dict(request='a'),r,t,1,True)
        self.assertEqual((row['switches'],row['over_at_switch'],row['first_over'],row['peak_block'],row['excess_ns']),
                         (1,1,2,2,1_000_000))
        part = dict(rows=[row],actor='fake',panel='pairs',pin='p',seal='s',native='n')
        report = w.combine([part])['totals']
        self.assertEqual(report['strict_within_and_over'],1)
        for other in (part,dict(part,actor='b'),dict(part,panel='contacts')):
            with self.assertRaises(ValueError):
                w.combine([part,other])

    def test_clock_inclusion(self):
        r,t = examples()
        for change in (dict(wait_ns=r['wait_ns']+1),dict(sim_us=500),dict(wall_ns=r['wait_ns']+10)):
            with self.assertRaises(ValueError):
                w.inspect(dict(request='a'),dict(r,**change),t,1,False)
        with self.assertRaises(ValueError):
            w.inspect(dict(request='a'),r,t,1,False,1)

    def test_model_not_added_to_loop(self):
        waits = [1000]*14
        waits[8] = 2_000_000_000
        tr = dict(camera=dict(ns=1),blocks=[dict(upper_ns=m,skill_ns=0,writer='direct') for m in waits])
        record = dict(wall_ns=sum(waits)+2,wait_ns=sum(waits),sim_us=14_000_000)
        row = w.inspect(dict(request='a'),record,tr,20,True,1_500_000_000)
        self.assertEqual(row['wait_ns'],sum(waits))
        self.assertEqual(row['over_count'],1)
        self.assertTrue(row['model']['alone_over'])
        for invalid in (True,0,waits[8],waits[8]+1):
            with self.assertRaises(ValueError):
                w.inspect(dict(request='a'),record,tr,20,True,invalid)


class Native(unittest.TestCase):
    def test_contacts_and_pairs(self):
        for panel in ('contacts','pairs'):
            name,pin,seal = w.rua.EXAMPLES[panel]
            plan = w.SHARED/(name+'.json')
            file = w.SHARED/(name+'.json.gz')
            result = w.external(plan,pin,file,seal)['panels']['submitted']
            self.assertEqual(result['panel'],panel)
            self.assertEqual(result['totals']['episodes'],4 if panel=='contacts' else 2)

    def test_tamper(self):
        name,pin,seal = w.rua.EXAMPLES['pairs']
        plan = w.read(w.SHARED/(name+'.json'))
        ev = w.rua.contacts.ref.read(w.SHARED/(name+'.json.gz'))
        cat = w.rua.catalog('pairs')
        for modify in (lambda d:d['traces'].pop(),lambda d:d['ledger']['records'].pop(),
                       lambda d:d['traces'][0]['blocks'][0].update(upper_ns=0)):
            changed = deepcopy(ev)
            modify(changed)
            for checksum in (seal,w.digest(changed)):
                with self.assertRaises(ValueError):
                    w.batch(cat,plan,pin,changed,checksum)
        with self.assertRaises(ValueError):
            w.batch(cat,plan,'0'*64,ev,seal)


if __name__=='__main__':
    unittest.main()
