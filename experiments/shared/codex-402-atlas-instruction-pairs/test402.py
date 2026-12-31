"""Exercise all three instruction changes with sealed witnesses; timings are synthetic."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import bundle402 as kit
from pairs import digest, export, record, registration, score, select, validate

ACTOR = digest('synthetic test; no model')


class Paired(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cat, examples = kit.sources()
        cls.ids = [e['id'] for e in examples]
        cls.reg = registration(cls.cat,ACTOR,cls.ids)
        cls.rows = []
        for n,j in enumerate(cls.reg['jobs']):
            s, = select(cls.cat,[j['pair']])
            signals = examples[n//2]['signals'][n%2]
            cls.rows.append(record(j,screen=s['screen'],signals=signals,sim_us=s['ticks']*50000,
                                   wall_ns=5_000_000_000,wait_ns=800_000_000))

    def check(self,rows):
        doc = dict(registration=self.reg,records=rows)
        return score(self.cat,ACTOR,self.ids,digest(self.reg),doc,digest(doc))

    def test_strict_both(self):
        out = self.check(self.rows)
        self.assertTrue(out['subset'])
        self.assertFalse(out['certified'])
        self.assertEqual({k:v['both'] for k,v in out['axes'].items()},{'mover':2,'order':1,'reference':1})
        self.assertTrue(all(r['signature']=='01' for r in out['pairs']))
        self.assertTrue(all(r['wall_minus_sim_ns'] < 0 and r['wait_ns']>0 for r in out['rows']))

    def test_swap_same_actions(self):
        rows = deepcopy(self.rows)
        for a,b in zip(rows[::2],rows[1::2]):
            a['signals'],b['signals'] = b['signals'],a['signals']
        x = self.check(rows)
        self.assertTrue(all(r['signature']=='10' for r in x['pairs']))
        self.assertEqual(x['axes']['mover']['both_relation'],2)
        self.assertEqual(x['axes']['order']['both_relation'],1)
        self.assertEqual(x['axes']['reference']['both_relation'],0)
        for a,b in zip(rows[::2],rows[1::2]):
            b['signals'] = a['signals']
        self.assertTrue(all(r['signature']=='11' for r in self.check(rows)['pairs']))

    def test_honest_denominators(self):
        a = self.cat['inventory']
        self.assertGreater(len(a['shared_single_moves']),0)
        self.assertEqual(a['meanings'],sum(g['meanings'] for g in a['axes'].values())-len(a['shared_single_moves']))
        full = registration(self.cat,ACTOR)
        self.assertEqual(full['jobs'][0],self.reg['jobs'][0])
        self.assertEqual(self.reg,registration(self.cat,ACTOR,self.ids[::-1]))
        for ids in ([],[self.ids[0]]*2,['398-00'],['367-10'],['../../outside']):
            self.assertRaises(ValueError,registration,self.cat,ACTOR,ids)
        self.assertRaises(ValueError,registration,self.cat,'missing')

    def test_tampered_evidence(self):
        for rows in (self.rows[:-1],self.rows[::-1],self.rows+self.rows[0:1],[self.rows[1]]+self.rows[1:]):
            self.assertRaises(ValueError,self.check,rows)
        for field,value in [('sim_us',14),('wall_ns',120_000_000_000),('wait_ns',-1),('wait_ns',True),
                            ('wait_ns',6_000_000_000),('signals',self.rows[0]['signals'][:-1])]:
            rows = deepcopy(self.rows)
            rows[0][field] = value
            self.assertRaises(ValueError,self.check,rows)
        for field in ('key','request','bddl','screen','seed'):
            rows = deepcopy(self.rows)
            rows[0]['binding'][field] = digest('wrong')
            self.assertRaises(ValueError,self.check,rows)
        self.assertRaises(ValueError,record,self.reg['jobs'][0],screen={},signals=[],sim_us=0,wall_ns=1,wait_ns=0)

    def test_wrong_identity_or_approval(self):
        doc = dict(registration=self.reg, records=self.rows)
        seal,mark = digest(doc), digest(self.reg)
        args = [self.cat,ACTOR,self.ids,mark,doc,seal]
        for i in (1,3,5):
            vals = list(args)
            vals[i] = digest('wrong')
            self.assertRaises(ValueError,score,*vals)
        cat = deepcopy(self.cat)
        cat['starts'][0]['requests'].reverse()
        self.assertRaises(ValueError,validate,cat)

    def test_export(self):
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as root:
            folder = Path(root)/'starts'
            inv = export(self.cat,folder,self.ids)
            self.assertEqual(inv['requests'],8)
            self.assertEqual(len(list(folder.rglob('*.bddl'))),8)
            self.assertRaises(FileExistsError,export,self.cat,folder,self.ids)


if __name__=='__main__':
    unittest.main()
