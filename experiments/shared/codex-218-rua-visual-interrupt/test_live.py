"""Model-free canaries for the supervised motion host and the paired analysis."""
import json
import unittest

import numpy as np

import review218 as a
from review218 import api,worker,panel


class Visual(unittest.TestCase):
    def setUp(self):
        self.obs = dict(robot0_eef_pos=np.zeros(3),robot0_eef_quat=np.array([0.,0.,0.,1.]),
                        robot0_gripper_qpos=np.zeros(2),private=5)
        self.commands,self.reads = [],[]
        self.skills = {k:np.zeros((280,7),np.float32) for k in ('keep','flush')}
        self.skills['flush'][150:,1] = -.25

    def step(self,u):
        self.commands.append(u.copy())
        return self.obs

    def camera(self,k):
        self.assertEqual(len(self.commands),150)
        self.reads.append(k)
        return np.full((256,256,3),len(self.reads),np.uint8)

    def play(self,answer):
        def respond(buf,ns):
            self.assertEqual(len(self.commands),150)
            self.assertEqual(set(json.loads(buf)),{'text','rgb'})
            stage,key,text,views = worker.unpack(buf)
            self.assertEqual((stage,text),(2,panel.question(1)))
            self.assertLess(ns,api.WALL)
            self.assertEqual([int(frame[0,0,0]) for frame in views],[1,2])
            if answer is None:
                raise TimeoutError('unknown response')
            return dict(question=key if answer!='swap' else 'a'*64,answer=answer)
        return api.play('synthetic',1,self.obs,self.step,self.camera,respond,self.skills)

    def test_continue(self):
        d = self.play('CONTINUE')
        self.assertEqual(self.reads,list(api.RGB))
        self.assertEqual((d['captures'],d['hits'],d['reads']),(2,2,4))
        self.assertEqual((d['grant']['end'],d['grant']['remaining']),(150,130))
        self.assertTrue(d['spent_rejected'])
        self.assertEqual(d['requested'],api.sha(np.stack(self.commands).tobytes()))
        self.assertEqual(d['branch'],'keep')

    def test_withdraw(self):
        d = self.play('WITHDRAW')
        self.assertEqual(d['branch'],'flush')
        self.assertEqual(np.stack(self.commands).tobytes(),self.skills['flush'].tobytes())
        self.assertEqual(d['origins'][8][:2],[151,170])

    def test_fallback(self):
        d = self.play('INVALID')
        self.assertEqual((d['branch'],d['answer']),('flush','INVALID'))

    def test_timeout(self):
        with self.assertRaises(TimeoutError):
            self.play(None)
        self.assertEqual(len(self.commands),150)

    def test_unbound(self):
        with self.assertRaises(ValueError):
            self.play('swap')
        self.assertEqual(len(self.commands),150)

    def test_bad_prefix(self):
        self.skills['keep'][149,0] = 1
        with self.assertRaises(ValueError):
            self.play('CONTINUE')
        self.assertFalse(self.commands)

    def test_camera(self):
        self.camera = lambda k: np.zeros((256,256,3),np.uint8)
        with self.assertRaises(ValueError):
            self.play('CONTINUE')
        self.assertEqual(len(self.commands),150)

    def test_paired(self):
        rows = [dict(start=i,goal=g,want=w,correct=(g//2==0),contact=True,opportunity=(g<2),
                     views=[i,g],query=(i,g,w)) for i in (0,1) for g in range(4) for w in range(2)]
        result = a.crossed(rows)
        self.assertEqual(result['goals']['correct'],4)
        self.assertEqual(result['active_skill']['correct'],0)
        self.assertEqual(result['eight']['n'],2)
        self.assertEqual(result['four']['n'],4)
        with self.assertRaises(ValueError):
            a.crossed(rows[:-1])
        rows[-1]['views'] = [4,1]
        with self.assertRaises(ValueError):
            a.crossed(rows)

    def test_score(self):
        rows = [dict(eligible=ok,reference=good if ok else None,answer='INVALID',correct=False,
                     strict=good if ok else None,tolerant=good if ok else None)
                for ok in (False,True) for good in (True,False)]
        counts = a.counts(rows)
        self.assertEqual((counts['n'],counts['valid'],counts['eligible']),(4,0,2))
        self.assertEqual((counts['right_and_strict'],counts['wrong_but_strict'],counts['selection_missed']),(0,1,1))

    def test_plan(self):
        p = a.locked()
        self.assertEqual((len(p['pilot']),len(p['rest'])),(16,112))
        self.assertEqual(worker.profile()['menu'],list(panel.MENU))
        with self.assertRaises(ValueError):
            a.card([],True)


if __name__=='__main__':
    unittest.main()
