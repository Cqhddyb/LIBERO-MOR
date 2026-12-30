"""Synthetic checks and, when present, a read-only public receipt audit."""
import copy
from pathlib import Path
import sys
import unittest
from types import SimpleNamespace

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import run338 as runner
from run338 import audit as a
from select338 import eligible, screen, TAGS, pin, HERE, read, oc, atlas, base


class Cases(unittest.TestCase):
    def test_registration(self):
        self.assertEqual(pin(screen()), a.start.ROSTER)
        self.assertEqual(screen()['first'],[0,1,2])
        self.assertEqual(screen()['eligible'],23)
        self.assertEqual(len(set(x['key'] for x in runner.contract()['jobs'])),16)
        for i,t in enumerate(TAGS):
            self.assertEqual([j['arm'] for j in a.tickets() if j['id'].startswith(t)],list(oc.order(i)))

    def test_inadmissible(self):
        row = screen()['baselines']['0']
        self.assertTrue(eligible([row,row]))
        bad = dict(row,contact=[[0,4]])
        self.assertFalse(eligible([bad,bad]))
        self.assertFalse(eligible([row,dict(row,trace='0'*64)]))

    def test_intent(self):
        schedule = [{'tick':i, 'delegate':i < 150} for i in range(0,280,10)]
        self.assertEqual(a.feedback(schedule,[0.,.006]+[0.]*5,-1)['corrected_at'],[150])
        for delta in (.005, float('nan'), -.01):
            with self.assertRaises(ValueError):
                a.feedback(schedule,[0.,delta]+[0.]*5,-1)

    def test_request_not_grant(self):
        # Different writers at tick 150 only. This display deliberately has no physics.
        models = {}
        for key,sign in [('ap',-1),('ar',1)]:
            x = np.zeros((280,7),np.float32)
            x[:,6] = -1
            x[80:220,6] = 1
            x[140:,1] = .2*sign
            models[key] = base.fit(x)
        s = screen()['requests']['0p']['instruction']
        for arm in ('hybrid','takeover'):
            upper = runner.Controller(models,{s:'ap'})
            lower = runner.Controller(models)
            writers = []
            for t in range(0,280,10):
                state = np.zeros(9,dtype='<f4')
                state[1] = .015 if t==150 else 0
                state[6] = 1.
                packet = oc.Packet(s,bytes(256*256*3),bytes(256*256*3),state.tobytes())
                _,grant,u = upper(packet)
                _,v = lower(packet)
                writers.append(oc._writer(arm,t,grant,writers[-1] if writers else None))
                self.assertEqual(u.tobytes()==v.tobytes(),t<140)
                if t==150:
                    self.assertLess(u[0,1],-.25)
            self.assertEqual(writers.index('direct'),15 if arm=='takeover' else 16)

    def test_contact_audit(self):
        scene = atlas.SCENES[screen()['test']]
        names = list(map(atlas.inst,scene.objects))
        poses = {n:[[0.,0.,0.,0.,0.,1.]]*281 for n in names}
        g = [False]*250+[True]*30
        fingers = [{}]*90+[{names[0]:3}]*30+[{}]*160
        robot = [sorted(f) for f in fingers]
        u = [-1.]*80+[1.]*140+[-1.]*60
        event = runner.events(SimpleNamespace(gripper=u,satisfied=g,fingers=fingers,robot_touch=robot,bodies=names))
        proc = a.metrics.score(scene.id,'ap',horizon=280,goal_met=g,fingers=fingers,executed_gripper=u,
                               poses=poses,robot_touch=robot)
        proc.pop('clock')
        flags = {k:k=='ap' for k in a.COLUMNS}
        end = dict(window=['3'*10]+['0'*10]*3, predicates=flags, supported=flags, language=None)
        p = dict(process=proc,endpoint=end)
        r = a.diagnose(event,p,'ap')
        self.assertEqual((r['grasp_first'],r['strict_first'],r['strict20'],r['tolerant']),(93,260,True,True))
        event['contact'][names[0]] = '0'*280
        with self.assertRaises(ValueError):
            a.diagnose(event,p,'ap')

    def test_contrast(self):
        self.assertEqual(a.outcome(True,False),'loss')
        self.assertEqual(a.outcome(False,True),'gain')
        with self.assertRaises(ValueError):
            a.outcome(None,False)
        with self.assertRaises(ValueError):
            a.verify({}, '0'*64)


if (HERE/'physical.json.gz').is_file():
    class Published(unittest.TestCase):
        def test_recount(self):
            card = read(HERE/'card.json')
            self.assertEqual(a.verify(a.load(HERE/'physical.json.gz'),card['seal']),card)

        def test_resealed_errors(self):
            doc = a.load(HERE/'physical.json.gz')
            for issue in ('replay','duplicate','camera','grant','missing','events','swap'):
                altered = copy.deepcopy(doc)
                rows = altered['trials']
                if issue=='replay':
                    rows[0]['replay']='f'*64
                elif issue=='duplicate':
                    rows[-1]=copy.deepcopy(rows[0])
                elif issue=='camera':
                    rows[0]['camera_ns'][0]=oc.LIMIT_NS
                elif issue=='grant':
                    rows[1]['wire']['grants'].pop()
                elif issue=='missing':
                    rows.pop()
                elif issue=='events':
                    rows[0]['events']['goal']='0'*279
                else:
                    rows[0],rows[1]=rows[1],rows[0]
                with self.assertRaises(ValueError):
                    a.verify(altered,pin(altered))
