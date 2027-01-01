"""Synthetic traces for the public handover analyzer. No private or physical inputs."""
from copy import deepcopy
from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[3]/'scripts'))
import vla_diag_rua_handover_effect as e


def fake(fork,edits):
    controls = [[0.]*7 for _ in range(e.N)]
    for t,k,value in edits:
        controls[t-1][k] = value
    raw = b''.join(struct.pack('<7f',*row) for row in controls)
    b = []
    for at in range(0,e.N,e.H):
        s = e.sha(raw[at*28:(at+e.H)*28])
        b.append(dict(packet=e.sha(str(at).encode()),at=at,applied=s,selected=s,
                      writer='direct' if at>=fork else 'skill'))
    return raw,dict(screen=e.sha(b'reset'),commands=e.sha(raw),blocks=b)


class Tests(unittest.TestCase):
    def setUp(self):
        self.u = [[0]*16 for _ in range(e.N)]
        self.v = deepcopy(self.u)
        self.a,self.x = fake(200,[])
        self.b,self.y = fake(160,[(161,0,-0.),(165,3,.25),(166,6,-.75),(167,0,-.25)])
        self.d = e.differences(self.a,self.b,self.x,self.y)

    def run_one(self):
        return e.response(self.x,self.y,self.u,self.v,self.d,target=2)

    def test_writer_wire_and_action(self):
        self.assertEqual(self.d['first_wire'],161)
        self.assertEqual(self.d['first_action'],165)
        self.assertEqual((self.d['wire_steps'],self.d['action_steps']),(4,3))
        self.assertEqual([self.d[k]['first'] for k in ('rotation','grip','xyz')],[165,166,167])
        result = self.run_one()
        self.assertEqual(result['first_writer'],161)
        self.assertIsNone(result['confirmation_after_decision_ms'])

    def test_isolated_jitter_does_not_count(self):
        for step in (165,166,168,169,170):
            self.v[step-1][8:11] = [600,800,0]
        self.v[165][12] = 4
        result = self.run_one()
        self.assertEqual(result['first_target_contact_difference'],166)
        self.assertEqual(result['responses_um']['1000'],dict(onset=168,confirmed=170))
        self.assertEqual(result['onset_minus_action_ticks'],3)
        self.assertEqual(result['confirmation_after_decision_ms'],500)
        self.assertIsNone(result['responses_um']['2000']['onset'])

    def test_bystanders_and_right_censor(self):
        for row in self.v[164:]:
            row[0],row[12] = 5000,1
        self.v[-1][9],self.v[-2][9] = 5000,5000
        result = self.run_one()
        self.assertIsNone(result['first_target_contact_difference'])
        self.assertIsNone(result['responses_um']['1000']['onset'])

    def test_writer_only(self):
        self.b,self.y = fake(160,[])
        self.d = e.differences(self.a,self.b,self.x,self.y)
        res = self.run_one()
        self.assertEqual(res['first_writer'],161)
        self.assertIsNone(res['first_action'])
        self.v[-1][8] = 1000
        self.assertRaises(ValueError,self.run_one)

    def test_changed_before_decision(self):
        self.v[159][8] = 1
        self.assertRaises(ValueError,self.run_one)
        self.v[159][8] = 0
        self.v[163][8] = 1
        self.assertRaises(ValueError,self.run_one)

    def test_wrong_packet_or_action_receipt(self):
        self.y['blocks'][8]['packet'] = 'changed'
        self.assertRaises(ValueError,self.run_one)
        self.y['blocks'][8]['packet'] = self.x['blocks'][8]['packet']
        self.d['first_wire'] = 181
        self.assertRaises(ValueError,self.run_one)

    def test_malformed_motion(self):
        for value in (None,-1,True,0,45):
            self.d['grip']['steps'] = value
            self.assertRaises(ValueError,self.run_one)
        self.assertRaises(ValueError,e.commands,self.a[:-1],self.x)
        bad,trace = fake(160,[(173,0,float('nan'))])
        self.assertRaises(ValueError,e.commands,bad,trace)

    def test_missing_or_wrong_subject(self):
        for bad in (False,-1,3):
            self.assertRaises(ValueError,e.response,self.x,self.y,self.u,self.v,self.d,target=bad)
        self.v.pop()
        self.assertRaises(ValueError,self.run_one)


if __name__=='__main__':
    unittest.main()
