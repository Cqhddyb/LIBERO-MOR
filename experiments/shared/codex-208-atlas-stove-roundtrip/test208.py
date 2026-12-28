import unittest
from unittest.mock import patch
from copy import deepcopy
from types import SimpleNamespace

import numpy as np

import run208 as run
from run208 import H, ARMS, audit, p, judge, encode, sha


def controls(initial='0'):
    new = '1' if initial=='0' else '0'
    change = initial*100+new*(H-100)
    restore = new*120+initial*(H-120)
    first = '0'*99+'1'+'0'*(H-100)
    other = '0'*119+'1'+'0'*(H-120)
    def events(t,c):
        return dict(truth=t,contacts=c,max_mm=0.,max_deg=0.)
    return dict(passive=events(initial*560,'0'*560),once=events(change+new*H,first+'0'*H),
                cycle=events(change+restore,first+other))


def fake(i):
    job = p.compile_task(i)[0]
    q = -.002 if job['initial']=='0' else .8
    initial = dict(trace='a'*64,end=sha(encode(i)),mm=.1,deg=.1,cross=False,background=False,
                   q=[q]*31,states=job['initial']*31)
    arms = {}
    for arm,events in controls(job['initial']).items():
        m = dict(start=initial['end'],prefix=dict(commands='b'*64,states='c'*64),states='d'*64,commands='e'*64,
                 end='f'*64,angles='0'*64,events=events,q_end=q if arm!='once' else (.5 if q<0 else -.001))
        arms[arm] = dict(key=job['keys'][arm],motion=m,replay=sha(encode(m)),grants=audit.grants(arm),wall_ns=40)
    return dict(index=i,bddl=job['bddl'],reset=initial,arms=arms)


class Cycles(unittest.TestCase):
    def test_non_complementary(self):
        self.assertEqual(''.join(map(judge.state,[-.001,-0.,0.,.49999,.5,2.])), '0---11')
        for q in (True, float('nan'), '1'):
            self.assertRaises(ValueError,judge.state,q)

    def test_controls(self):
        for initial in '01':
            doc = judge.qualify(initial,controls(initial))
            self.assertTrue(doc['eligible'])
            self.assertEqual([doc['branches'][k]['endpoint'] for k in ARMS],[True,False,True])
            self.assertEqual([doc['branches'][k]['strict_cycle'] for k in ARMS],[False,False,True])
            self.assertEqual(doc['branches']['cycle']['second']['first_three'],123)

    def test_touch_not_optional_or_retroactive(self):
        d = controls()['cycle']
        for pos,contact in [(101,'1'),(100,'2'),(100,'4'),(100,'0')]:
            x = dict(d,contacts='0'*pos+contact+'0'*(H-pos-1)+d['contacts'][H:])
            self.assertTrue(judge.score('0',x)['endpoint_without_cycle'])
        self.assertTrue(judge.score('0',dict(d,contacts=d['contacts'][:-1]+'4'))['endpoint_without_cycle'])

    def test_terminal_and_damage(self):
        d = controls()['cycle']
        hit = '22'+d['contacts'][2:]
        self.assertTrue(judge.score('0',dict(d,max_mm=10.,max_deg=10.,contacts=hit))['strict_cycle'])
        for k,x in [('max_mm',10.1),('max_deg',10.1),('contacts','222'+hit[3:]),('truth',d['truth'][:-10]+'-'+'0'*9)]:
            self.assertFalse(judge.score('0',dict(d,**{k:x}))['strict_cycle'])
        for k,x in [('max_mm',-1),('max_deg',float('nan')),('contacts',hit+'0'),('truth','?'*560)]:
            self.assertRaises(ValueError,judge.score,'0',dict(d,**{k:x}))

    def test_different_prefix(self):
        d = controls()
        d['once']['truth'] = '-'+d['once']['truth'][1:]
        self.assertRaises(ValueError,judge.qualify,'0',d)
        row = fake(0)
        arm = row['arms']['cycle']
        arm['motion']['prefix']['commands'] = 'f'*64
        arm['replay'] = sha(encode(arm['motion']))
        self.assertRaises(ValueError,audit.check,0,row)

    def test_plan(self):
        jobs = p.locked()[0]['jobs']
        self.assertEqual(p.locked()[1],audit.PLAN)
        self.assertEqual(len({j['bddl'] for j in jobs}),24)
        for i,job in enumerate(jobs):
            _,text = p.compile_task(i)
            self.assertEqual(text.count('(turn'+job['actions'][1]+' flat_stove_1)'),2)
            self.assertNotIn('cabinet',text)
            self.assertEqual(job['seed'],208000+i//3)
            self.assertEqual(job['room'],p.ROOMS[i%3])

    def test_reset_and_scope(self):
        row = fake(0)
        row['reset']['cross'] = True
        self.assertRaises(ValueError,audit.check,0,row)
        row['arms'] = {}
        self.assertEqual(audit.check(0,row),dict(rejected=['contact'],eligible=False))
        row['reset']['q'][0] = 0.
        self.assertRaises(ValueError,audit.check,0,row)
        self.assertRaises(ValueError,audit.check,1,row)

    def test_no_partial_or_foreign(self):
        pilot = [fake(i) for i in range(3)]
        self.assertRaises(ValueError,audit.report,pilot)
        doc = audit.report(pilot,True)
        self.assertEqual([doc['motions'],doc['grants'],doc['handbacks_with_ticks']],[9,9,6])
        for key,value in [('key','0'*64),('grants',[]),('replay','0'*64),('wall_ns',p.WALL_NS)]:
            tampered = deepcopy(pilot)
            tampered[0]['arms']['once'][key] = value
            self.assertRaises(ValueError,audit.report,tampered,True)

    def test_passive_transport(self):
        obs = dict(robot0_eef_pos=np.zeros(3),robot0_eef_quat=np.array([0.,0.,0.,1.]),robot0_gripper_qpos=np.zeros(2))
        cmds = []
        def step(u):
            cmds.append(u)
            return obs
        # A no-physics loop can finish within one tick of a coarse host clock.
        with patch.object(run,'monotonic_ns',side_effect=range(562)):
            log,_ = run.control(SimpleNamespace(advance=step,actions=cmds),p.compile_task(0)[0],'passive',obs)
        self.assertEqual(log,[])
        self.assertEqual(len(cmds),560)
        np.testing.assert_array_equal(np.stack(cmds),np.tile(run.g.NEUTRAL,(560,1)))

    def test_stop_preserves_all_tickets(self):
        result = audit.check_stop()
        self.assertIsNone(result['full_score'])
        self.assertEqual(sum(result[k] for k in ('paired_motions','verified_unpaired','interrupted','unissued')),72)
        self.assertRaises(RuntimeError,run.run,None,None)
        for group in result['control_comparisons']:
            self.assertTrue(group['branches']['passive']['endpoint_without_cycle'])
            self.assertTrue(group['branches']['cycle']['strict_cycle'])
            self.assertFalse(group['branches']['once']['strict_cycle'])

    def test_no_replacement(self):
        doc = audit.read(audit.HERE/'stopped.json')
        self.assertRaises(ValueError,audit.stopped,dict(doc,all_score=0))
        self.assertRaises(ValueError,audit.stopped,dict(doc,unissued=doc['unissued'][1:]))
        bad = deepcopy(doc)
        bad['unpaired']['key'] = bad['interrupted']['key']
        self.assertRaises(ValueError,audit.stopped,bad)
        doc['complete'][0]['arms']['cycle']['grants'][1]['can_act'] = True
        self.assertRaises(ValueError,audit.stopped,doc)
