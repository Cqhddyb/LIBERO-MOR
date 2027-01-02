"""Only synthetic responses; a model is not necessary for checking the join."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import panel485 as p


def artificial(plan, jobs, decide):
    checks = p.read(p.prev.MODEL/'gate.json')['checks'][:4]
    rows = []
    for j,m in zip(jobs,plan['registration'],strict=True):
        v = decide(j)
        text = p.canonical(dict(feedback=v))
        check, = [r for r in checks if r['text']==text]
        rows.append(dict(header=m['header'],packet=m['packet'],response=p.sha(text.encode()),value=v,
                         ns=1,wait_ns=10,length=432,input_tokens=p.digest('artificial tokens'),
                         output_tokens=p.digest(check['generated']),generated=len(check['generated'])))
    return rows


class TestPanel(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan,cls.jobs = p.design()
        cls.turns = artificial(cls.plan,cls.jobs,lambda job:job['arm']=='fresh')

    def test_packet_identity(self):
        h = p.history()
        for m in self.plan['registration']:
            p.prev.old.lift.register(h,m)
        self.assertEqual({k:len(v) for k,v in h.items()},dict(key=708,packet=816,header=836))
        group = self.plan['registration']
        self.assertEqual([r['header'] for r in group],sorted((r['header'] for r in group),
                         key=lambda head:p.digest(['carry-supervisors-v1',head])))
        small = [m for root in (p.age.q.HERE,p.age.HERE) for m in p.read(root/'questions.json')['registration']]
        self.assertEqual({r['packet'] for r in small},{r['packet'] for r in group})
        self.assertTrue({r['key'] for r in small}.isdisjoint(r['key'] for r in group))

    def test_exact_source(self):
        coords = {p.coordinates(j):j for j in self.jobs}
        for i in range(32):
            for b in (True,False):
                current,old = [coords[k,i,b] for k in p.ARMS]
                self.assertEqual(current['text'],old['text'])
                a,c,w = current['images']
                self.assertNotEqual(a,c)
                self.assertEqual(old['images'],[a,a,w])
                self.assertEqual(current['images'],coords['fresh',i,not b]['images'])
                self.assertNotEqual(current['text'],coords['fresh',i,not b]['text'])

    def test_join(self):
        groups = p.join(self.plan,self.jobs,self.turns)
        for arm, rows in groups.items():
            self.assertEqual(set(rows),{(n,b) for n in range(32) for b in (True,False)})
            self.assertTrue(all(t['value'] is (arm=='fresh') for t in rows.values()))

    def test_duplicate_and_clock(self):
        for k,v in [('packet',p.digest('other')),('header',self.turns[1]['header']),('ns',11),('wait_ns',True),
                    ('generated',0),('value',0),('output_tokens',p.digest(None))]:
            turns = deepcopy(self.turns)
            turns[0][k] = v
            with self.subTest(field=k), self.assertRaises(ValueError):
                p.join(self.plan,self.jobs,turns)
        for rows in (self.turns[1:], self.turns[::-1], self.turns[:-1]+self.turns[:1], self.turns+self.turns[:1]):
            with self.assertRaises(ValueError):
                p.join(self.plan,self.jobs,rows)

    def test_actor_and_replay(self):
        wrong = deepcopy(self.plan)
        wrong['actor']['media'] = p.age.q.ACTOR
        with self.assertRaises(ValueError):
            p.join(wrong,self.jobs,self.turns)
        archive = {r['packet']:r for root in (p.age.q.HERE,p.age.HERE) for r in p.read(root/'turns.json')}
        with self.assertRaisesRegex(ValueError,'borrowed'):
            p.join(self.plan,self.jobs,[archive[m['packet']] for m in self.plan['registration']])

    def test_guard_reuse(self):
        h = p.history()
        item = self.plan['registration'][0]
        p.prev.old.lift.register(h,item)
        for k in item:
            fake = {field:p.digest(field) for field in item}
            fake[k] = item[k]
            with self.assertRaises(ValueError):
                p.prev.old.lift.register(h,fake)


if __name__ == '__main__':
    unittest.main()
