import copy
from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parent))
import read373 as a
import run373


class Qualification(unittest.TestCase):
    def test_identity(self):
        self.assertEqual(a.pin(a.plan()),a.lock())
        self.assertEqual(sorted(sum(a.PHASES.values(),())),list(range(16)))
        for i in range(16):
            u,v = [a.task.generate(i,k)[0] for k in (0,1)]
            self.assertEqual(u['items'],v['items'])
            self.assertEqual(u['semantic'],v['semantic'][::-1])
            self.assertEqual(u['seed'],373000+i)
            self.assertEqual(u['zones_mm']['slot_'+u['items'][2]][:2],[55,0])
            self.assertEqual(u['items'][2],'cream_cheese' if i%8<4 else 'butter')
            self.assertNotIn('mug',a.task.generate(i,1)[1])
            self.assertEqual(u['instruction'],a.task.base.generate(a.task.LAYOUTS[i],0)[0]['instruction'])
        for i,j in ((16,0),(0,True),(-1,0),(1,2)):
            self.assertRaises(ValueError,a.task.generate,i,j)

    def test_visibility(self):
        pair = a.old.originals()[0]['screens']
        for s in pair:
            s['pixels'][2]=11
        self.assertEqual(a.screen(pair),['distractor_visibility'])
        for s in pair:
            s['pixels'][2]=12
        self.assertEqual(a.screen(pair),[])
        pair[0]['rgb']['agentview']='0'*64
        self.assertEqual(a.screen(pair),['unequal_agentview'])
        pair[0]['start']['end']='1'*64
        self.assertRaises(ValueError,a.screen,pair)

    def test_no_recycled_controls(self):
        d = a.old.originals()[0]
        d['plan'] = a.lock()
        self.assertRaises(ValueError,a.assess,d,0,d['plan'])
        d['arms']=[]
        self.assertRaises(ValueError,a.assess,d,0,d['plan'])
        self.assertRaises(ValueError,a.summary,[d],a.PILOT,d['plan'])
        self.assertRaises(ValueError,a.permit,'rerun')


if __name__=='__main__':
    unittest.main()
