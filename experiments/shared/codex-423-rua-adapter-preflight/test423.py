"""Protocol fixtures only. Exercises the real CPU subprocess API, never simulation."""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

import numpy as np

HERE = Path(__file__).resolve().parent
S = HERE.parents[2]/'scripts'
sys.path.insert(0,str(S))
import vla_diag_rua_preflight as check


def cli(*args,ok=True):
    r = subprocess.run([sys.executable,'-B','-I',str(S/'vla_diag_rua_preflight.py'),*map(str,args)],
                       capture_output=True,text=True,timeout=60)
    if (r.returncode==0)!=ok:
        raise AssertionError((r.returncode,r.stdout,r.stderr))
    if not ok:
        assert not r.stdout and 'error:' in r.stderr
    return r.stdout if ok else r.stderr


def module(root,name,body):
    path = root/(name+'.py')
    path.write_text('import numpy as np\nclass Policy:\n    def reset(self): self.i=0\n'
                    '    def predict(self,obs):\n        self.i+=1\n        '+body+'\n',encoding='ascii')
    return path


class Worker(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.motor = HERE/'example_skill.py'

    def test_demo_end_to_end(self):
        path = self.root/'checked.json'
        r = json.loads(cli('--demo','--require-hybrid','--out',path))
        self.assertEqual(r,json.loads(path.read_bytes()))
        self.assertTrue(r['synthetic'] and r['hybrid_transition_observed'])
        self.assertFalse(r['certified'] or r['physical_trials'])
        expected = []
        grants = {1:1,2:2,6:3,14:4}
        for b in range(1,15):
            for j in range(20):
                row = (grants[b]/16,0,0,0,0,0,.625) if b in grants else (0,0,j/64,0,0,0,-.375)
                expected.append(struct.pack('<7f',*row))
        self.assertEqual(r['applied_sha256'],sha256(b''.join(expected)).hexdigest())
        self.assertEqual((r['returns'],r['remaining_after_return'],r['next_direct'],r['delegated_again'],
                          r['terminal_returns'],r['gripper_outside_minus_one_zero_one']),(4,3,2,1,1,280))
        self.assertEqual(r['camera'],dict(requests=36,captures=28,hits=8))
        self.assertIn('new file',cli('--demo','--out',path,ok=False))
        self.assertEqual(r,json.loads(path.read_bytes()))
        print('continuous tape:',r['applied_sha256'])

    def test_direct_checks_sensors(self):
        body = """assert len(obs)==6 and obs['instruction'].startswith('Adapter check')
        t=(self.i-1)*10
        for i,k in enumerate(('agentview_image','robot0_eye_in_hand_image')):
            im=obs[k]
            assert im.shape==(256,256,3) and im.dtype==np.uint8
            assert im[43,68].tolist()==[68,43,(t+101*i)%256]
        assert np.array_equal(obs['robot0_eef_pos'],np.float32([t/1000,0,1.1]))
        assert np.array_equal(obs['robot0_eef_quat'],np.float32([0,0,0,1]))
        assert np.array_equal(obs['robot0_gripper_qpos'],np.float32([.02,-.02]))
        return np.zeros((10,7),np.float32)"""
        upper = module(self.root,'direct',body)
        r = json.loads(cli('--upper',upper,'--chunk',10))
        self.assertEqual((r['blocks'],r['returns'],r['skill_path'],r['camera']['hits']),(28,0,'absent',0))
        self.assertEqual(json.loads(cli('--upper',upper,'--chunk',10,'--skill',self.motor))['skill_path'],'untested')

    def test_no_takeover(self):
        for i,body in enumerate(('return None','return None if self.i==14 else np.zeros((20,7),np.float32)')):
            args = ['--upper',module(self.root,'no'+str(i),body),'--skill',self.motor]
            r = json.loads(cli(*args))
            self.assertEqual((r['returns'],r['next_direct'],r['terminal_returns']),(14 if not i else 1,0,1))
            self.assertIn('not a takeover',cli(*args,'--require-hybrid',ok=False))

    def test_invalid_block(self):
        for i,expr in enumerate(('np.zeros((20,7))','np.zeros((7,20),np.float32)',
                                 'np.full((20,7),1.01,np.float32)','np.full((20,7),np.nan,np.float32)')):
            path = module(self.root,'bad'+str(i),'return '+expr)
            target = self.root/'none.json'
            self.assertIn('preflight failed',cli('--upper',path,'--out',target,ok=False))
            self.assertFalse(target.exists())

    def test_bad_delegation_and_chunk(self):
        path = module(self.root,'none','return None')
        self.assertIn('undeclared delegation',cli('--upper',path,ok=False))
        self.assertIn('recursive delegation',cli('--upper',path,'--skill',path,ok=False))
        self.assertIn('needs --skill',cli('--upper',path,'--require-hybrid',ok=False))
        self.assertIn('must divide',cli('--upper',path,'--chunk',13,ok=False))


class Audit(unittest.TestCase):
    def test_reject_tampering(self):
        sink = check.Sink()
        def direct(packet,cut):
            return None,1
        def motor(packet,cut):
            return np.zeros((20,7),np.float32),1
        t = dict(ticks=280,wall_limit_ns=check.LIMIT,screen=sink.screen)
        tape,wall,trace = check.runtime.control(t,sink.state(),sink.write,sink,check.TEST,dict(chunk=20),direct,motor)
        check.audit(20,sink,tape,wall,trace,True)
        for edit in (lambda r:r['grants'].pop(),lambda r:r['blocks'].pop(),
                     lambda r:r['grants'][-1].update(physical_can_act=True),
                     lambda r:r['camera'].update(hits=0),lambda r:r['camera'].update(ns=True),
                     lambda r:r['blocks'][0].update(packet='a'*64),lambda r:r['blocks'][0].update(upper_ns=wall),
                     lambda r:r['blocks'][0].update(selected='0'*64),lambda r:r['blocks'][0].update(skill_ns=True)):
            altered = deepcopy(trace)
            edit(altered)
            with self.assertRaises(ValueError):
                check.audit(20,sink,tape,wall,altered,True)
        for raw,ns in ((tape[:-28],wall),(tape,check.LIMIT),(tape,float(wall))):
            with self.assertRaises(ValueError):
                check.audit(20,sink,raw,ns,trace,True)


if __name__=='__main__':
    unittest.main()
