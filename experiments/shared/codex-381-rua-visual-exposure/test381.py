from copy import deepcopy
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import read381 as a
import pixels381 as px


class TestFit(unittest.TestCase):
    def test_pairs_never_switch_banks(self):
        p = a.plan()
        self.assertEqual(len(p['groups']),16)
        for j,targets in enumerate(a.ROLE_TARGETS):
            self.assertEqual(set(targets),{a.generate(i,j)[0]['semantic'][0] for i in a.INDICES})
            self.assertEqual(set(targets),{a.generate(i,1-j)[0]['semantic'][1] for i in a.INDICES})
            for i in a.INDICES:
                job = a.generate(i,j)[0]
                self.assertIn('white_yellow_mug',job['items'])
                side = job['zones_mm']['slot_'+job['items'][j]][1]
                self.assertEqual(720*side,a.ref.task.shift(a.direction(i),('a','b')[j])[j])
        with self.assertRaises(ValueError):
            a.generate(0,1)

    def test_tie_not_first_or_optimistic(self):
        self.assertFalse(px.nearest([7,7,10],[True,False,True])['redirect'])
        self.assertTrue(px.nearest([3,1,1,1],[False,True,False,True])['redirect'])
        for bad in ([],[-1],[True],[px.MAX_DISTANCE+1]):
            with self.assertRaises(ValueError):
                px.nearest(bad,[True])

    def test_prefix_identity_and_jump(self):
        start = {'id':'synthetic'}
        arm = a.group(8)['arms'][1]
        offset = a.ref.task.shift(a.direction(8),'a')
        sig = [[0]*14+[7,0] for _ in range(16)]
        for r in sig[12:]:
            r[1] = offset[0]
        m = dict(key=arm['key'],start=a.pin(start),states='1'*64,commands='2'*64,raw='3'*64,
                 first12='4'*64,event_pre='5'*64,event_post='6'*64,offset_um=offset,sim_us=800000,signals=sig)
        r = dict(key=arm['key'],motion=m,images=['7'*64,'8'*64],capture_ns=[1,2],
                 replay_ns=7,wall_ns=9,replayed=a.pin(m))
        a.check_arm(r,arm,8,start)
        for ix,col,value in ((12,1,0),(11,12,1),(15,14,6)):
            bad = deepcopy(r)
            bad['motion']['signals'][ix][col] = value
            bad['replayed'] = a.pin(bad['motion'])
            with self.assertRaises(ValueError):
                a.check_arm(bad,arm,8,start)

    def test_rgb_only_stream(self):
        if sys.flags.no_site:
            self.skipTest('run with -I (NumPy) to test actual isolated pipe')
        black,white = bytes(px.SIZE),bytes([255])*px.SIZE
        env = dict(os.environ,CUDA_VISIBLE_DEVICES='',OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1')
        frames = (black+white)*6
        with tempfile.TemporaryDirectory() as work:
            data = subprocess.check_output([sys.executable,'-I','-B',str(Path(px.__file__).resolve())],cwd=work,
                                           input=b'\x06\x00'+frames+b'Q'+white+black,env=env,timeout=25)
        fit,test = map(json.loads,data.splitlines())
        self.assertEqual(fit['pairs'],[[px.sha(black),px.sha(white)]]*6)
        self.assertEqual(test['pair'],[px.sha(white),px.sha(black)])
        d = px.MAX_DISTANCE
        self.assertEqual(test['distances'],[[d//4]*6,[d//4]*6,[d]*6])


if __name__=='__main__':
    unittest.main()
