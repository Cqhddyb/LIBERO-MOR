"""No actual robot, images or worker needed."""
import copy
import unittest
from unittest.mock import patch

import numpy as np

import run247 as r
from run247 import card,RoleFrames,base
from vla_diag_rua_hybrid import INPUTS


def frame(value):
    return np.full((256,256,3),value,np.uint8)


def service(capture=lambda c:frame(17),publish=r.publish):
    return RoleFrames(capture,publish,version='test',permissions={s:r.sensor.CAMERAS for s in r.ROLES})


def observation():
    return dict(zip(INPUTS[2:],(np.zeros(3),np.array([0.,0.,0.,1.]),np.zeros(2))))


class CameraTests(unittest.TestCase):
    def test_permissions_and_mutation(self):
        img = frame(83)
        for role in r.ROLES:
            f = service(lambda c:img)
            with self.assertRaises(ValueError): f.read(0,r.FRONT,role)
            f.bind()
            f.read(0,r.FRONT,role).fill(123)
            data = f.read(0,r.FRONT,'skill')
            self.assertFalse(data[:,:128].any())
            self.assertTrue((data[:,128:]==83).all())
            self.assertTrue((f.read(0,r.FRONT,'planner')==83).all())
            self.assertTrue((img==83).all())
            self.assertEqual((f.requests,f.captures,f.published,f.hits),(3,1,2,2))
            self.assertFalse(f.read(140,r.FRONT,'planner').any())
            self.assertTrue(f.read(150,r.FRONT,'planner').all())
            with self.assertRaises(ValueError): f.read(140,r.FRONT,role)
            with self.assertRaises(ValueError): f.bind()

    def test_foreign_camera_does_not_capture(self):
        given = {'planner':[r.FRONT],'skill':[r.FRONT,r.WRIST]}
        f = RoleFrames(lambda c:frame(19),r.publish,version='v',permissions=given)
        given['planner'].append(r.WRIST)
        f.bind()
        for args in [(1,r.WRIST,'planner'),(5,r.FRONT,'debug'),(True,r.FRONT,'skill')]:
            with self.assertRaises(ValueError): f.read(*args)
        self.assertEqual(f.requests,0)
        self.assertTrue(f.read(0,r.WRIST,'skill').all())
        self.assertEqual(f.published,1)
        with self.assertRaises(ValueError): f.read(0,r.WRIST,'planner')
        with self.assertRaises(ValueError): RoleFrames(frame,r.publish,version='q',permissions={'q':'cam'})

    def test_no_partial_release(self):
        def fail(t,c,p,x):
            if p=='skill': raise RuntimeError('failed publication')
            return x
        f = service(publish=fail)
        f.bind()
        with self.assertRaises(RuntimeError): f.read(0,r.FRONT,'planner')
        with self.assertRaises(ValueError): f.read(1,r.FRONT,'planner')
        self.assertEqual((f.captures,f.published),(1,0))

    def test_isolated_episodes(self):
        f,g = service(),service(lambda c:frame(48))
        f.bind();g.bind()
        self.assertTrue((g.read(1,r.FRONT,'planner')==48).all())
        self.assertTrue((f.read(1,r.FRONT,'planner')==17).all())
        f.read(1,r.FRONT,'planner').fill(0)
        self.assertTrue((g.read(1,r.FRONT,'planner')==48).all())

    def test_bad_sensor(self):
        for f in [service(lambda c:np.ones((3,3))),service(publish=lambda *args:None)]:
            f.bind()
            with self.assertRaises(ValueError): f.read(0,r.FRONT,'planner')
            with self.assertRaises(ValueError): f.read(0,r.WRIST,'skill')

    def test_clock_survives_handoff(self):
        t = [0]
        def sensor(c):
            t[0] += 4
            return frame(5)
        f = service(sensor)
        h = r.CommandWindow('test',observation(),lambda a:observation(),budget=1,frames=f,wall_ns=8,clock=lambda:t[0])
        h.read(r.FRONT,frame=0,profile='skill')
        h.read(r.FRONT,frame=0,profile='planner')
        key = h.issue('skill',1,frame=0)
        h.submit(key,[[0.]*7])
        self.assertTrue(h.grants[0]['returned'])
        with self.assertRaises(base.WallDeadline): h.read_final(r.FRONT,frame=1,profile='planner')
        with self.assertRaises(base.WallDeadline): h.read_final(r.FRONT,frame=1,profile='skill')
        self.assertEqual(f.captures,2)
        self.assertFalse(h.availability()['can_issue'])

    def test_tampered_publish(self):
        f = service(publish=lambda t,c,s,x:x)
        h = r.CommandWindow('test',observation(),None,budget=1,wall_ns=r.GUARD,frames=f)
        with self.assertRaisesRegex(ValueError,'mask'): r.observe(h,0,0,[])


class ProtocolTests(unittest.TestCase):
    def test_roster(self):
        entries,old = r.locked()
        self.assertEqual(card.pin(entries),r.PLAN)
        self.assertEqual(len({t for e in entries for t in e['tickets'].values()}),40)
        self.assertEqual([old[g]['label']['branch'] for g in range(20)],[x['branch'] for x in entries])
        with self.assertRaises(ValueError): card.audit('pilot',dict(plan=r.PLAN,split='pilot',pairs=[]))

    def test_full_synthetic_horizon(self):
        class Fake:
            def __init__(self): self.env=self;self.tick=0
            def _get_observations(self): return observation()
            def get_sim_state(self): return np.asarray([self.tick])
            def step(self,a):
                self.tick += 1
                return observation(),0,False,{}
        def sense(env,c,rend): return {'color':frame(19 if c==r.FRONT else 43)}
        entries,old = copy.deepcopy(r.locked())
        for g in (0,1):
            ref = old[g]['arms'][0]
            ref['views'] = [r.sha(frame(v).tobytes()) for v in (19,43)]*29
            ref['views'][28] = card.BLACK
            tape = np.zeros((280,7),dtype=np.float32)
            with patch.object(r,'locked',return_value=(entries,old)),patch.object(r.sensor,'observe',sense),\
                    patch.object(base.pc,'check_sim_healthy',return_value=None):
                arms = [r.timed(Fake(),None,entries[g],m,tape) for m in entries[g]['order']]
            pair = dict(group=g,arms=arms,replay=arms[0]['prefix'])
            old[g]['replay']['full'] = pair['replay']
            entries[g]['reference'] = card.pin(old[g])
            card.check(entries[g],old[g],pair)
            for k,v in [('deliveries','a'*64),('captures',0),('wall_ns',r.GUARD),('returns',False),('ticket','0'*64)]:
                bad = copy.deepcopy(pair)
                bad['arms'][0][k] = v
                with self.assertRaises(ValueError): card.check(entries[g],old[g],bad)
            bad = copy.deepcopy(pair)
            bad['arms'][1]['views'][1][2] = bad['arms'][1]['views'][1][0]
            with self.assertRaises(ValueError): card.check(entries[g],old[g],bad)


if __name__=='__main__':unittest.main()
