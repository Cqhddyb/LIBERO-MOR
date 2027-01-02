"""Contract tests only. No policy or simulator execution."""
from pathlib import Path
import struct
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import physical492 as w
from plan492 import tool, design, digest, grid, PHASES, query, keys, history, card, canonical


class Contract(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.spec = design()[0]
        cls.raw = b''.join(struct.pack('<7f', (t+1)/300, .4, -.2, .1, .3, -.6, -1.) for t in range(280))

    def test_plan(self):
        self.assertEqual(digest(self.spec),'c073c15fc998e0b3a9afafdb94f11933563213c4799553dfd5db629ba01122d5')
        self.assertEqual(len(set(keys(self.spec,'pilot')+keys(self.spec,'rest'))),194)
        self.assertEqual([len(grid(p)) for p in PHASES],[8,24])
        self.assertEqual(len({(i,j,k) for p in PHASES for i,j,k,_ in grid(p)}),32)

    def test_words(self):
        for phase in PHASES:
            g = grid(phase)
            self.assertEqual(2*sum(e[-1] for e in g),len(g))
            for a,b in zip(g[::2],g[1::2]):
                self.assertEqual(a[:2]+a[3:],b[:2]+b[3:])
                self.assertEqual((a[2],b[2]),(2,9))

    def test_sensor_precision(self):
        self.assertEqual(tool.hand_um(struct.pack('<6f',.4,.5,-.8,.43,.46,.7)),50000)
        self.assertEqual(tool.hand_um(struct.pack('<6f',.4,.5,0,.4,.5,.6)),0)
        for v in [bytes(8),struct.pack('<6f',0.,0.,0.,1.,0.,float('nan')),bytearray(24)]:
            with self.assertRaises(ValueError):
                tool.hand_um(v)

    def test_action_content(self):
        for loss in (2,9):
            for patch in (False,True):
                sent,proof = tool.intervene(self.raw,loss,patch)
                self.assertNotEqual(sent,card.intervene(self.raw,loss,patch)[0])
                a = list(struct.iter_unpack('<7f',self.raw))
                for t,cmd in enumerate(struct.iter_unpack('<7f',sent)):
                    xy = (0.,0.) if 132 <= t < 132+loss else a[t-17 if patch and 146 <= t < 154 else t][:2]
                    self.assertEqual(cmd,xy+a[t][2:])
                self.assertEqual(proof['delivered'],tool.sha(sent))
                with self.assertRaises(ValueError):
                    tool.intervene(self.raw,loss,patch,received=sent[:-1]+b'x')

    def test_bad_tape(self):
        for args in [(self.raw,9,1),(bytes(280*28),9,True),(self.raw,True,False),
                     (self.raw[:-4]+struct.pack('<f',1.2),2,True)]:
            with self.assertRaises(ValueError):
                tool.intervene(*args)

    def test_only_visible_difference(self):
        row = self.spec['points']['pilot'][0]
        views = [digest(i) for i in range(3)]
        tool_q,shadow = [query(row,views,39999,v) for v in (True,False)]
        lines = tool_q['text'].splitlines()
        self.assertIn('39.999 millimeters',lines.pop(2))
        self.assertEqual('\n'.join(lines),shadow['text'])
        self.assertEqual(shadow,query(self.spec['points']['pilot'][1],views,65000,False))
        self.assertNotEqual(tool_q['header'],shadow['header'])
        with self.assertRaises(ValueError):
            query(row,views[:1]*3,1,True)

    def test_boolean_sole_authority(self):
        for flag in (True,False):
            for value in (True,False):
                for um in (10,64999,65000,100000):
                    self.assertEqual(tool.answer(value,flag,um),dict(write=value!=flag,sensor_only=um<65000))
        with self.assertRaises(ValueError):
            tool.answer(0,True,1)

    def test_time(self):
        self.assertEqual([tool.remaining(t) for t in (1,50000000,50000001,350000000,350000001)], [7,7,6,1,0])
        for bad in (-1,0,True,1.2,120000000000):
            with self.assertRaises(ValueError):
                tool.remaining(bad)

    def test_atomic_reservation(self):
        with TemporaryDirectory() as tmp:
            store = Path(tmp).resolve()
            w.vacant([store],['a'])
            w.rt.reserve(store,'a')
            with self.assertRaises(ValueError):
                w.vacant([store],['a'])
            with self.assertRaises(FileExistsError):
                w.rt.reserve(store,'a')

    def test_history(self):
        self.assertEqual(len(history()['header']),836)


if __name__ == '__main__':
    unittest.main()
