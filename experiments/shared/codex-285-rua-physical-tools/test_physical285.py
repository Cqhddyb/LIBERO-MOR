import unittest
import run285 as r


class Physical(unittest.TestCase):
    def test_alignment(self):
        jobs = r.build()
        self.assertEqual(r.pin(jobs),r.PLAN)
        self.assertEqual([j['slot'] for j in jobs[:16]],[k//4 for k in range(16)])
        self.assertEqual(set(j['slot'] for j in jobs),set(r.swap.registry())-{85})
        for i in range(0,600,4):
            block = jobs[i:i+4]
            self.assertEqual(len(set(j['reset'] for j in block)),1)
            self.assertEqual([j['tool'] for j in block],['TT','BT','TB','BB'])
            self.assertEqual([j['camera'] for j in block],[j['key'] for j in r.swap.registry()[block[0]['slot']]])

    def test_old_vocabulary_only(self):
        for j in r.build():
            scene = r.api.SCENES[j['scene']]
            if j['goal'] in r.api.square.SPLIT:
                v = r.vocabulary(scene,j['goal'])
                self.assertTrue(r.split.plan.vocabulary(v))
                self.assertNotEqual(v.start(0),scene.start(0))
            else:
                self.assertRaises(ValueError,r.vocabulary,scene,j['goal'])

    def test_stages(self):
        pilot = r.order('pilot')
        self.assertEqual(pilot['ids']+r.order('rest',r.pin(pilot))['ids'],list(range(600)))
        for phase,prior in (('pilot',r.pin(pilot)),('rest','0'*64),('all',None),('rest',None)):
            self.assertRaises(ValueError,r.order,phase,prior)
        for idx in (-1,False,600):
            self.assertRaises(ValueError,r.job,idx)

    def test_nonmatching(self):
        for i in (0,1):
            d = dict(reset=r.job(i+4)['reset'],sim_us=28_000_000)
            row = dict(ticket=r.ticket(i),physical=d,replay=r.pin(d))
            self.assertRaises(ValueError,r.inspect,i,row)
            self.assertRaises(ValueError,r.inspect,i+4,row)


if __name__=='__main__':
    unittest.main()
