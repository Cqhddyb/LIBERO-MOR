"""No private files, no new calls. Missing-value tests plus a closed pilot cross-check."""
from copy import deepcopy
from itertools import product
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import attrition420 as a
from attrition420 import c, s
from test_cross420 import group


class Bounds(unittest.TestCase):
    def test_every_pattern_with_one_missing(self):
        keys = [a.position(r) for r in group()]
        for missing in keys:
            for bits in product((False,True),repeat=7):
                measured = dict(zip((k for k in keys if k!=missing),bits,strict=True))
                b = a.endpoints({**measured,missing:None})
                for metric in ('strict','both'):
                    d = []
                    for value in (False,True):
                        scores = []
                        for m in c.CELLS:
                            v = [measured.get(k,value) for k in keys if k[2]==m]
                            scores.append(sum(v) if metric=='strict' else int(all(v)))
                        d.append(sum(n*sign for n,sign in zip(scores,(1,-1,-1,1))))
                    self.assertEqual(b['interaction'][metric],sorted(d))

    def test_no_mate_imputation(self):
        t = {a.position(r):False for r in group()}
        t['test',1,c.CELLS[0]] = None
        self.assertEqual(a.endpoints(t)[c.CELLS[0]],dict(strict=[0,1],both=[0,0]))
        t['test',0,c.CELLS[0]] = True
        self.assertEqual(a.endpoints(t)[c.CELLS[0]],dict(strict=[1,2],both=[0,1]))
        for value in (None,0,'False'):
            t['test',0,c.CELLS[0]] = value
            with self.assertRaises(ValueError):
                a.endpoints(t)
        t.pop(('test',0,c.CELLS[0]))
        with self.assertRaises(ValueError):
            a.endpoints(t)

    def test_known_half_of_incomplete_start(self):
        slots,items = {},[]
        for k,r in enumerate(group()):
            key = s.REJECTED if k==1 else str(k)
            slots[a.position(r)] = (key,r['surface'],r['pool'])
            if k!=1:
                items.append((key,r))
        obs = a.validate(slots,items)
        q = a.panel(slots,obs)
        self.assertIsNone(q['descriptive_only'])
        self.assertEqual(q['observed'][c.CELLS[0]]['known'],1)
        for rows in (items[1:],items+items[:1],items+[(s.REJECTED,group()[1])],[('bad',items[0][1])]+items[1:]):
            with self.assertRaises(ValueError):
                a.validate(slots,rows)
        for key,val in [('packet','other'),('pool','x'),('right_head',False),('strict',1),('reference','err')]:
            bad = deepcopy(items)
            bad[0][1][key] = val
            with self.assertRaises(ValueError):
                a.validate(slots,bad)


class Pilot(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import vla_diag_rua as rua
        cls.cat = rua.catalog('pairs')
        cls.fit,cls.plans = c.prepare(cls.cat)

    def test_exact_position(self):
        a.entered(self.cat,self.plans)
        slots = a.original(self.cat,self.plans)
        self.assertEqual([k for k,v in slots.items() if v[0]==s.REJECTED],[('400-06',1,'substitute_pooled')])

    def test_validate_single_reader_against_complete_pilot(self):
        published = c.check(self.cat,self.fit,self.plans,'pilot')
        pilot = c.json.loads(c.gzip.decompress((c.HERE/'pilot.json.gz').read_bytes()))
        rows,transport = [],c.Counter()
        lookup = {r['id']:r for r in self.cat['starts']}
        for name in c.ARMS:
            plan = self.plans['pilot'][name]
            data = pilot[name]
            for j,r,t in zip(s.jobs(plan),data['ledger']['records'],data['traces'],strict=True):
                start = lookup[j['pair']]
                item = dict(record=r,trace=t)
                row,cost = a.fragment(start,plan,j,item,self.fit[name])
                rows.append(row)
                transport.update(cost)
        self.assertEqual(rows,published['rows'])
        self.assertEqual(dict(transport),published['transport'])
        for field,val in [('sim_us',0),('wait_ns',1),('wall_ns',True),('binding',{})]:
            bad = deepcopy(item)
            bad['record'][field] = val
            with self.assertRaises(ValueError):
                a.fragment(start,plan,j,bad,self.fit[name])


if __name__=='__main__':
    unittest.main()
