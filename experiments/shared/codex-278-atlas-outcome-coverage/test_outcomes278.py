from copy import deepcopy
from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE),str(HERE.parents[2]/'scripts')]
import audit278 as independent
import vla_diag_atlas_outcomes as s


def example():
    # One grounded intent, two starts at the first surface and one at the second.
    left,right = [dict(identity=dict(policy=i*40,adapter='d'*64,reset_seed=1),block=10) for i in 'ab']
    atoms = [['on','target','plate']]
    tasks = [dict(request_id=str(i),scene_id='g'+str(i),arena=w,start_id='s'+str(i),seed=i,
                  physical_sha256=s.pin(['world',i]),bddl_sha256=s.pin(['bddl',i]),semantic_id=s.pin(atoms),
                  predicates=atoms,prompt='place the target on the plate',source='example')
             for i,w in enumerate(('first','first','second'))]
    plan = dict(schema=s.SCHEMA,ledger='a'*64,hz=20,peers=dict(left=left,right=right),requests=tasks)
    def row(r,p):
        key = s.key(r,p)
        return dict(request=r['request_id'],key=key,raw=s.pin(key),replay=s.pin([key,1]),reset=r['physical_sha256'],
                    strict=False,tolerant=False,other_run3=False,first=None,strict20=None,
                    quality={k:False for k in s.TAGS},full=clock(280))
    obs = {p:[row(r,x) for r in tasks] for p,x in plan['peers'].items()}
    obs['left'][0].update(strict=True,first=clock(280))
    obs['right'][1].update(strict=True,first=clock(250),strict20=True)
    return plan,s.pin(plan),dict(plan=s.pin(plan),observations=obs)


def clock(t):
    return dict(ticks=t,calls=(t+9)//10,wall_ns=t*1000000,blocked_ns=t*333000)


class Portable(unittest.TestCase):
    def test_actual_panel(self):
        p,e,c = [s.read(HERE/n) for n in independent.LOCKS]
        self.assertEqual(s.score(p,independent.LOCKS['plan.json.gz'],e),c)
        self.assertEqual(len(s.by_goal(p,s.pin(p),e)['meanings']),350)
        self.assertEqual([c['single']['by_peer'][k]['coverage']['strict']['any_request']['yes']
                          for k in ('molmo','tbd')],[22,22])
        self.assertEqual([c['single']['by_peer'][k]['coverage']['strict']['repeat_each_surface']['yes']
                          for k in ('molmo','tbd')],[10,0])

    def test_balanced_and_same_surface(self):
        a = s.score(*example())['single']
        p = a['by_peer']['left']
        self.assertEqual(p['process']['strict']['rate'],1/3)
        self.assertEqual(p['coverage']['strict']['exact'],[1,4])
        self.assertEqual(p['process']['insufficient_followup'],1)
        self.assertIsNone(p['process']['strict20']['rate'])
        self.assertEqual(a['paired'][0]['meanings']['strict']['same_surface_different_requests'],1)
        self.assertEqual(a['paired'][0]['requests']['strict']['both'],0)

    def test_single_peer_and_hold_loss(self):
        p,_,e = example()
        del p['peers']['left'],e['observations']['left']
        e['plan'] = s.pin(p)
        e['observations']['right'][1]['strict'] = False
        a = s.score(p,e['plan'],e)['single']
        self.assertEqual(a['paired'],[])
        self.assertEqual(a['by_peer']['right']['process']['lost_after_strict20'],s.rate(1,1))
        self.assertIsNone(a['by_surface']['second']['by_peer']['right']['process']['first'])

    def test_distinct_surfaces(self):
        p,x,e = example()
        b = e['observations']['right']
        b[1].update(strict=False,strict20=None,first=None)
        b[2].update(strict=True,first=clock(280))
        a = s.score(p,x,e)['single']['paired'][0]
        self.assertEqual(a['meanings']['strict']['different_surfaces'],1)

    def test_design_before_outcome(self):
        p,x,e = example()
        p['requests'][0]['prompt'] = 'other'
        with self.assertRaises(ValueError): s.score(p,x,e)
        e['plan'] = s.pin(p)
        with self.assertRaises(ValueError): s.score(p,e['plan'],e)
        p['requests'][1]['predicates'][0][1] = 'changed'
        with self.assertRaises(ValueError): s.index(p,s.pin(p))

    def test_incoherent_events(self):
        for edit in [dict(strict20=False),dict(reset='7'*64),dict(first=None),dict(raw='x'),
                     dict(strict=1),dict(tolerant=True,other_run3=True),dict(key='8'*64),
                     dict(quality={k:True for k in s.TAGS}),dict(full=dict(clock(280),calls=29)),
                     dict(first=dict(clock(280),blocked_ns=0)),dict(first=clock(260),strict20=True,strict=False)]:
            p,x,e = example()
            e['observations']['left'][0].update(edit)
            with self.subTest(edit=edit), self.assertRaises(ValueError): s.score(p,x,e)

    def test_missing_or_reused_receipts(self):
        for error in ('dropped','duplicate','raw','reset','foreign'):
            p,x,e = example()
            a = e['observations']['left']
            if error=='dropped': a.pop()
            if error=='duplicate': a[0] = deepcopy(a[1])
            if error=='raw': a[1]['raw'] = a[0]['raw']
            if error=='reset':
                for peer in e['observations'].values(): peer[1]['reset'] = peer[0]['reset']
            if error=='foreign': a[1]['request'] = 'other'
            with self.subTest(error=error), self.assertRaises(ValueError): s.score(p,x,e)

    def test_not_nested(self):
        p,x,e = example()
        a = e['observations']['left']
        a[1]['tolerant'] = True
        a[1]['quality']['with_regrasp'] = True
        group = s.score(p,x,e)['single']['by_peer']['left']['process']
        self.assertEqual(group['strict_vs_tolerant'],dict(left_only=1,right_only=1,both=0,neither=1))
        self.assertEqual(group['tolerant_tags']['with_regrasp'],1)


if __name__=='__main__':
    unittest.main()
