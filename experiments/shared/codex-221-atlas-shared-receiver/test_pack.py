from copy import deepcopy
import unittest

import numpy as np

import run221 as r
from run221 import plan,pack,bank,g,judge


class SharedReceiver(unittest.TestCase):
    def setUp(self):
        self.scene = pack.scene(r.job(0)['scene'])
        self.a,self.b,self.plate,self.receiver,self.spare = map(bank.inst,self.scene.objects)
        self.atoms = dict(ap='0'*560,ar='0'*255+'3'*305,bp='0'*560,br='0'*540+'3'*20)
        self.fingers = {bank.inst(k):'0'*560 for k in self.scene.objects}
        self.fingers[self.a] = '0'*100+'3'*80+'0'*380
        self.fingers[self.b] = '0'*380+'3'*80+'0'*100
        self.other = dict(by_body={n:dict(max_mm=0,max_deg=0,contact_ticks=0,within_limits=True)
                                   for n in (self.plate,self.spare)},contact_ticks=0,minimal_effect=True)
        self.streams = dict(atoms=self.atoms,fingers=self.fingers,collateral=self.other)
        self.events = [[103,130,170],[103,130,170]]

    def flags(self):
        return judge.witness(self.scene.id,self.streams,self.events)

    def test_new_goal_not_new_graph(self):
        jobs,pin = plan.locked()
        self.assertEqual(pin,'be7d70795ee54a70ba1a93214689b523547ec27277f10389c6f080c3e8c2421d')
        self.assertEqual((len(jobs),len({j['semantic'] for j in jobs})),(82,61))
        self.assertEqual(len({j['end'] for j in jobs}),82)
        for j in jobs:
            s = g.scene(j['slot'])
            with self.assertRaises(ValueError):
                s.compile(0,'ar-br')
            with self.assertRaises(ValueError):
                pack.scene(s.id).compile(1)
            self.assertEqual(r.r.signature(pack.scene(s.id)).objects,s.objects)
        self.assertEqual(len(bank.ASSIGNMENTS),6)

    def test_real_joint_criterion(self):
        good = self.flags()
        self.assertTrue(good['witnessed'] and good['retained'] and good['loss_ticks']==0)
        self.atoms['ar'] = self.atoms['ar'][:-1]+'1'
        self.assertTrue(self.flags()['strict'])
        self.assertFalse(self.flags()['witnessed'])
        self.assertFalse(self.flags()['retained'])

    def test_second_grasp_not_a_loss(self):
        self.assertEqual(self.flags()['loss_ticks'],0)
        self.atoms['ar'] = self.atoms['ar'][:300]+'0'+self.atoms['ar'][301:]
        flags = self.flags()
        self.assertTrue(flags['witnessed'] and flags['retained'])
        self.assertEqual((flags['first_loss_tick'],flags['loss_ticks']),(301,1))
        self.atoms['ar'] = '0'*300+'3'*260
        self.assertIsNone(self.flags()['retained'])
        self.assertIsNone(self.flags()['loss_ticks'])

    def test_contact_is_not_a_witness(self):
        self.fingers[self.plate] = '0'*557+'111'
        self.other['contact_ticks'] = self.other['by_body'][self.plate]['contact_ticks'] = 3
        self.other['minimal_effect'] = False
        flags = self.flags()
        self.assertTrue(flags['other_run3'])
        self.assertFalse(flags['strict'] or flags['tolerant'] or flags['witnessed'])

    def test_bad_or_unavailable_motion(self):
        self.events[1][2] = None
        self.assertFalse(self.flags()['witnessed'])
        self.events[1][0] = 104
        with self.assertRaises(ValueError):
            self.flags()
        self.atoms['ar'] = self.atoms['ar'][:-1]
        with self.assertRaises(ValueError):
            judge.score(self.scene.id,self.streams)

    def test_geometry(self):
        for i in range(4):
            s=pack.scene(r.job(i)['scene'])
            axes = np.eye(3) if s.receiver=='basket' else np.array([[0.,0.,1.],[0.,1.,0.],[-1.,0.,0.]])
            a,b = r.destinations(s,np.zeros(2),axes,[.04,.078,.135],np.array([-.1,0.]))
            self.assertTrue(np.allclose(a,-b) and a[0]<0)
            self.assertAlmostEqual(np.linalg.norm(b),np.hypot(.028,.028) if s.receiver=='basket' else .060)

    def test_wrong_competing_predicate(self):
        self.atoms['ap'] = '0'*555+'1'+'0'*4
        self.assertTrue(self.flags()['strict'])
        self.assertFalse(self.flags()['witnessed'])
        bad = deepcopy(self.streams)
        del bad['collateral']['by_body'][self.plate]
        with self.assertRaises(ValueError):
            judge.score(self.scene.id,bad)
