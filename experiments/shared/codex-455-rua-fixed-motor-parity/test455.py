"""Synthetic motor replies only. No simulated or physical action and no model request."""
from copy import deepcopy
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[3]/'scripts'))
import vla_diag_rua_motor_parity as m


class Motor(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.frozen,cls.answers = m.demo(12)
        cls.tape = m.verify(cls.frozen,cls.answers)[1]

    def test_three_real_pipes(self):
        expected = '4438de408e780de731b2dbb554f7982db0ed6d34b3c87a4842f0b26ee9029b56'
        for h in (8,12):
            report = m.replay(*m.demo(h))
            self.assertIsNone(report['success'])
            self.assertEqual(report['new_inferences'],0)
            self.assertEqual({v['applied'] for v in report['routes'].values()},{expected})
            a = report['routes']['alternate']
            self.assertEqual((a['returns'],a['next_direct'],a['terminal_returns'],a['camera']['hits']),
                             (18,17,1,36) if h==8 else (12,12,0,24))
            self.assertEqual(a['counts']['direct']['discarded'],0 if h==8 else 8)
            self.assertEqual(a['counts']['direct']['delivered'],136)
            self.assertEqual(a['counts']['skill']['delivered'],144)
            self.assertEqual(report['routes']['direct']['counts']['skill']['blocks'],0)

    def test_native_orientation(self):
        data,key = m.packet(8)
        header,rgb = data.split(b'\n',1)
        message = json.loads(header)
        self.assertEqual(message['views'],['agentview_image','robot0_eye_in_hand_image'])
        self.assertEqual(set(message['state']),{'instruction','robot0_eef_pos','robot0_eef_quat','robot0_gripper_qpos'})
        images = np.frombuffer(rgb,dtype=np.uint8).reshape(2,256,256,3)
        self.assertEqual(images[0,0,2].tolist(),[2,255,8])
        self.assertEqual(images[1,-1,4].tolist(),[4,0,109])
        self.assertNotEqual(key,m.packet(264)[1])  # equal RGB, different proprioception

    def test_order_and_coverage(self):
        for kind in ('packet','skip','reverse','bool','duplicate','pin','metadata'):
            obj = deepcopy(self.answers)
            blocks = obj['blocks']
            if kind=='packet': blocks[0]['packet'] = blocks[1]['packet']
            if kind=='skip': blocks.pop()
            if kind=='reverse': blocks.reverse()
            if kind=='bool': blocks[0]['t'] = False
            if kind=='duplicate': blocks[1] = blocks[0]
            if kind=='pin': obj['pin'] = '0'*64
            if kind=='metadata': blocks[0]['role'] = 'direct'
            self.assertRaises(ValueError,m.verify,self.frozen,obj)

    def test_entire_native_tail(self):
        for bad in (True,float('nan'),float('inf'),1.1,.1,None,'0'):
            obj = deepcopy(self.answers)
            obj['blocks'][-1]['chunk'][-1][6] = bad
            self.assertRaises(ValueError,m.verify,self.frozen,obj)
        obj = deepcopy(self.answers)
        obj['blocks'][-1]['chunk'].pop()
        self.assertRaises(ValueError,m.verify,self.frozen,obj)

    def test_independent_expectations(self):
        good = m.expected(12,'alternate',self.tape)
        for key in ('proposed','applied','returns','terminal_returns','delegated_again','next_direct','counts','camera'):
            self.assertRaises(ValueError,m.compare,12,'alternate',self.tape,dict(good,**{key:None}))
        changed = self.tape[:-1]+bytes([self.tape[-1]^1])
        self.assertEqual(m.expected(12,'alternate',changed)['applied'],good['applied'])
        self.assertRaises(ValueError,m.compare,12,'alternate',changed,good)

    def test_seal_and_duplicates(self):
        with TemporaryDirectory() as tmp:
            f = Path(tmp)/'only.json'
            m.save(f,self.answers)
            self.assertEqual(m.ledger(f,m.sha(f.read_bytes())),self.answers)
            self.assertRaises(FileExistsError,m.save,f,self.frozen)
            self.assertRaises(ValueError,m.ledger,f,'0'*64)
            f.write_bytes(b'{"blocks":[],"blocks":[]}')
            self.assertRaises(ValueError,m.ledger,f,m.sha(f.read_bytes()))

    def test_policy_and_width(self):
        for h in (True,1.,0,21): self.assertRaises(ValueError,m.plan,m.DEMO,h)
        self.assertRaises(ValueError,m.plan,'opaque',8)
        self.assertRaises(ValueError,m.replay,dict(self.frozen,policy='a'*64),self.answers)
        self.assertRaises(ValueError,m.replay,dict(self.frozen,ticks=288),self.answers)


if __name__=='__main__':
    unittest.main()
