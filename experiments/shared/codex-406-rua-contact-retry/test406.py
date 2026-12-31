"""Synthetic checks only. No simulator, fitted weights or real inference."""
from copy import deepcopy
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import contact406 as c


class Branches(unittest.TestCase):
    def test_stall_and_shift(self):
        tape = b''.join(bytes([i%251+1])*28 for i in range(280))
        fault = c.commands(tape,True,True)
        self.assertEqual(fault[:120*28],tape[:120*28])
        for i in range(120,160):
            self.assertEqual(fault[i*28:i*28+12],bytes(12))
            self.assertEqual(fault[i*28+12:i*28+28],tape[i*28+12:i*28+28])
        self.assertEqual(fault[160*28:],tape[120*28:240*28])
        self.assertEqual(c.commands(tape,True,False)[160*28:],tape[160*28:])
        self.assertEqual(c.commands(tape,False,False),tape)

    def test_decision_not_its_consequence(self):
        a = ([i for i in range(280)], dict(blocks=[dict(packet=i,applied=i) for i in range(14)]))
        b = deepcopy(a)
        b[0][160] = -1
        b[1]['blocks'][8]['applied'] = -1
        c.match(a,b,160)
        for what,k in [('packet',8),('applied',7)]:
            other = deepcopy(b)
            other[1]['blocks'][k][what] = -2
            with self.assertRaises(ValueError):
                c.match(a,other,160)
        b[0][159] = -1
        with self.assertRaises(ValueError):
            c.match(a,b,160)

    def test_authority_or_motion(self):
        trace = dict(commands='head',blocks=[dict(writer='skill' if i<8 else 'direct',applied=i) for i in range(14)])
        wanted = dict(tape='head',blocks=list(range(14)))
        c.verify_arm(trace,wanted,True)
        with self.assertRaises(ValueError):
            c.verify_arm(trace,wanted,False)
        trace['blocks'][6]['applied'] = 77
        with self.assertRaises(ValueError):
            c.verify_arm(trace,wanted,True)

    def test_no_opportunity_and_overcorrection(self):
        def arm(ok):
            return dict(strict=ok,low_impact=ok,opposite=False,protected=False,ever_lost=False,lost_at_end=False)
        rows = [dict(pair='abc',side=i,condition=cond,keep=arm(cond=='clean'),retry=arm(cond=='stall'),
                     in_contact=True,observation={'dx_um':10000 if cond=='clean' else -9999})
                for i in range(2) for cond in c.CONDITIONS]
        doc = dict(rows=rows,transport={})
        p = c.summarize([doc])['strategies']
        self.assertEqual(p['retry']['clean']['damage'],[2,2])
        self.assertIsNone(p['retry']['clean']['rescue'])
        self.assertEqual(p['proprio']['stall']['rescue'],[2,2])
        self.assertEqual(p['proprio']['clean']['damage'],[0,2])
        self.assertEqual(p['keep']['stall']['both'],0)
        self.assertEqual(p['proprio'],p['ceiling'])
        with self.assertRaises(ValueError):
            c.summarize([doc,doc])
        with self.assertRaises(ValueError):
            c.choose(rows,[1]*4)
        rows.pop()
        with self.assertRaises(ValueError):
            c.summarize([doc])

    def test_bound_observations(self):
        job = dict(pair='400-52',side=0)
        text = c.h.pairs.reference.generate(52,0)[0]['instruction'].encode()
        def packet(x):
            return len(text).to_bytes(4,'little')+text+bytes(2*c.SIZE)+c.struct.pack('<f',x)+bytes(32)
        a,b = packet(.1),packet(.12)
        trace = dict(blocks=[dict(packet=c.sha(a if i==6 else b)) for i in range(9)])
        with TemporaryDirectory() as temp:
            folder = Path(temp)/'observations'
            folder.mkdir()
            path = folder/c.sha(b)
            path.write_bytes(a+b)
            obs,frames = c.observation(Path(temp),trace,job)
            self.assertEqual(obs['dx_um'],20000)
            self.assertEqual(list(map(len,frames)),[c.SIZE]*3)
            path.write_bytes(b+a)
            with self.assertRaises(ValueError):
                c.observation(Path(temp),trace,job)


if __name__=='__main__':
    unittest.main()
