"""No simulator or weights; use synthetic trajectories plus the public 410 qualification projections."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[2]/'scripts'))
import vla_diag_contact_host as h
from vla_diag_contact_host import digest, ref
import vla_diag_contact_runtime as runtime
from test410 import trace


def fake(cat,plan):
    doc = dict(plan=digest(plan),records=[],traces=[])
    s = cat['starts'][0]
    for j in plan['jobs']:
        role = j['role']
        contacts = [81,104] if role%2 else [81]
        signals = trace(role//2,contacts)
        row = h.pairs.record(j,screen=s['screen'],signals=signals,sim_us=14000000,wall_ns=400,wait_ns=21)
        blocks = []
        for i in range(14):
            key = digest([role,i])
            blocks.append(dict(at=i*20,packet=digest(['sample',role,i]),selected=key,applied=key,
                               writer='skill' if i%2 else 'direct',upper_ns=1,skill_ns=i%2))
        grants = [dict(start=k-20,limit=k,end=k,reason='completed',returned=True,remaining=280-k,
                       physical_can_act=k<280) for k in range(40,281,40)]
        t = dict(screen=j['screen'],states=digest(['s',role]),commands=digest(['a',role]),raw=digest(['r',role]),
                 blocks=blocks,grants=grants,camera=dict(requests=42,captures=28,hits=14,ns=45),replay_ns=80)
        t['replayed'] = digest(h.host.motion(s,row,t))
        doc['records'].append(row)
        doc['traces'].append(t)
    return doc


class ContactHost(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cat = h.catalog()
        cls.args = ('1'*64,'2'*64,'3'*64,20)
        cls.plan = h.freeze(cls.cat,['410-00'],*cls.args)
        cls.ev = fake(cls.cat,cls.plan)

    def verify(self,ev):
        return h.verify(self.cat,self.plan,digest(self.plan),ev,digest(ev))

    def test_scope(self):
        self.assertEqual(digest(self.cat),'4930405a5b4605a7305bbf9b4c5a6419606d6f5d0c85c8399a881f98f2b8b57b')
        full = h.freeze(self.cat,None,*self.args)
        self.assertEqual(len(full['jobs']),60)
        self.assertEqual(full['jobs'][:4],self.plan['jobs'])
        self.assertEqual(len(set(j['key'] for j in full['jobs'])),60)
        for ids in ([],['410-11'],['410-00']*2):
            with self.assertRaises(ValueError):
                h.freeze(self.cat,ids,*self.args)
        for n in (False,3,0,21):
            with self.assertRaises(ValueError):
                h.freeze(self.cat,None,*self.args[:-1],n)
        bad = deepcopy(self.plan)
        bad['jobs'].pop()
        with self.assertRaises(ValueError):
            h.check_plan(self.cat,bad,digest(bad))

    def test_rejudge_physical_controls(self):
        correct = idle = other = 0
        for phase in ref.PHASES:
            for group in ref.verify(phase)['records']:
                for j,run in enumerate(group['arms']):
                    g = h.judge(run['motion']['signals'],j%4)
                    if j==4:
                        idle += g['nominal20'] and not g['inclusive']
                    else:
                        correct += g['strict']
                        other += g['completed'] not in (None,j)
        self.assertEqual((correct,idle,other),(62,16,0))

    def test_limit_is_additive(self):
        for n in (0,1,2,3):
            frames = trace(0,[80])
            for k in range(n):
                frames[k][12] = 4
            g = h.judge(frames,0)
            self.assertEqual(g['strict'],n==0)
            self.assertEqual(g['limited_brush'],n in (1,2))
            self.assertEqual(g['inclusive'],n<=2)
            self.assertFalse(h.judge(frames,1)['inclusive'])
            self.assertFalse(h.judge(frames,2)['inclusive'])

    def test_brush_keeps_other_gates(self):
        original = trace(0,[80])
        original[5][12] = 4
        for col,value in ((8,5001),(7,5001),(14,3),(16,1),(15,3),(17,49999)):
            frames = deepcopy(original)
            frames[-1][col] = value
            self.assertFalse(h.judge(frames,0)['inclusive'])
        frames = trace(0,[81,104])
        frames[95][12] = 4
        self.assertFalse(h.judge(frames,1)['inclusive'])
        frames = trace(0,[81,120])
        frames[95][12] = 4
        self.assertTrue(h.judge(frames,1)['inclusive'])

    def test_complete(self):
        r = self.verify(self.ev)
        a,t = r['card'],r['transport']
        self.assertEqual((a['requests'],a['strict'],a['all_four'],a['meanings_all']),(4,4,1,4))
        self.assertEqual(a['both_counts'],[2,2])
        self.assertEqual(a['both_objects'],[2,2])
        self.assertEqual((t['returned'],t['actionable'],t['switch_to_direct']),(28,24,24))
        self.assertEqual(t['hits'],56)
        self.assertEqual(t['wall_ns'],t['wait_ns']+t['camera_ns']+t['other_ns'])

    def test_no_credit_for_wrong_instructions(self):
        doc = deepcopy(self.ev)
        for j,(r,t) in enumerate(zip(doc['records'],doc['traces'])):
            r['signals'] = trace(0,[83])
            t['replayed'] = digest(h.host.motion(self.cat['starts'][0],r,t))
        a = self.verify(doc)['card']
        self.assertEqual(a['wrong_instruction'],dict(both=1,object=1,count=1))
        self.assertEqual((a['strict'],a['nominal_only'],a['all_four']),(1,3,0))
        self.assertEqual(a['signatures'],{'410-00':[0,0,0,0]})

    def test_even_resealed_bad_receipts(self):
        for change in (lambda a,b:a.pop(),lambda a,b:b.pop(),lambda a,b:b.reverse(),lambda a,b:a.reverse(),
                       lambda a,b:a[0]['binding'].update(role=False),lambda a,b:a[0]['signals'].pop(),
                       lambda a,b:a[0].update(wall_ns=120000000000),lambda a,b:a[0].update(wait_ns=22),
                       lambda a,b:b[0]['grants'][0].update(returned=False),lambda a,b:b[0]['camera'].update(hits=0),
                       lambda a,b:b[0]['blocks'][1].update(applied='f'*64),lambda a,b:b[0].update(raw='0'*64),
                       lambda a,b:b[0].update(replay_ns=0),lambda a,b:b[0].update(screen='0'*64)):
            ev = deepcopy(self.ev)
            change(ev['records'],ev['traces'])
            with self.assertRaises(ValueError):
                self.verify(ev)


if __name__=='__main__':
    unittest.main()
