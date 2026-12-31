"""Synthetic framing checks without loading a model or evaluating a task."""
import io
from pathlib import Path
import struct
import sys
from time import perf_counter_ns as now
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parent))
import fit374 as f
from fit374 import policy as p
import brain374


class Cases(unittest.TestCase):
    def test_only_train(self):
        q = f.lock()
        self.assertEqual([i for i,h in q['training']],[*range(8),*range(16,24),*range(72,80),*range(88,96)])
        for b,part in enumerate(q['slots']):
            for slot,g in enumerate(part):
                self.assertEqual(len(g),2)
                for i in g:
                    self.assertEqual(i>=72,bool(b))
                    self.assertIn(slot,[f.f.label(i,j) for j in (0,1)])
        for i in (8,24,49,80,373000):
            self.assertRaisesRegex(ValueError,'not a development',f.development_image,None,None,i,'')

    def test_wire(self):
        text = 'slide only the butter without lifting it test'
        raw = bytes(p.prev.SIZE)
        for x in (10,-298465,0):
            data = p.packet(text,raw,x)
            stream = io.BytesIO(data+data)
            for _ in range(2):
                self.assertEqual(p.receive(stream),(data,x,0,text,raw))
            self.assertIsNone(p.receive(stream))
        for x in (True,0.5,None,3000000,-3000000):
            self.assertRaises(ValueError,p.packet,text,raw,x)
        for bad in (b'a',data[:-4],data[:32]):
            self.assertRaises(ValueError,p.receive,io.BytesIO(bad))

    def test_branch_and_selection(self):
        mock = struct.pack('<2d',-2,2)+b'a'*p.WIDTH+b'b'*p.WIDTH
        for x,b in ((0,0),(-1,0),(1,1)):
            packet = p.packet('slide only the cream cheese without lifting it test',bytes(p.prev.SIZE),x)
            row = p.reply(packet,x,mock,now(),logits=[1.,2.,4.,3.])
            self.assertEqual((row['head'],row['branch']),(10,b))
            self.assertEqual(row['packet'],p.sha(packet))
            self.assertEqual(row['commands'],p.sha((b'a' if not b else b'b')*p.prev.SPAN))
            self.assertRaises(ValueError,p.reply,packet,x+1,mock,now(),logits=[1.,2.,4.,3.])
        for data in (mock[1:],struct.pack('<2d',2.,2.)+mock[16:],struct.pack('<2d',2.,float('nan'))+mock[16:]):
            self.assertRaises(ValueError,p.select,data,3)

    def test_reject_old_anchor(self):
        self.assertRaises(ValueError,f.enroll,f.read(f.PREV/'gate.json'))


if __name__=='__main__':
    unittest.main()
