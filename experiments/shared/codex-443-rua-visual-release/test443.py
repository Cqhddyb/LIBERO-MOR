"""Artificial cases, no simulation, policy call, archive or reservation."""
from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import release443 as a
import bridge443 as b


def fake(i,j,v,word=0):
    text = a.texts(i)[j].encode()
    return len(text).to_bytes(4,'little')+text+bytes([v])*a.SIZE+bytes([v+1])*a.SIZE+bytes([word])*36


class TestProtocol(unittest.TestCase):
    def test_no_pose_or_old_wrist(self):
        first,now = fake(0,0,9),fake(0,0,33)
        key,raw,frames,call = b.unpack(first+now,0,0)
        self.assertEqual(frames,[bytes([k])*a.SIZE for k in (9,33,34)])
        self.assertEqual(raw,b.unpack(first[:-a.SIZE-36]+bytes(a.SIZE+36)+fake(0,0,33,5),0,0)[1])
        self.assertEqual(call['observations'],list(map(a.sha,(first,now))))
        self.assertNotEqual(key,b.unpack(now+first,0,0)[0])
        for blob in (first, first+now+now, first+fake(0,1,33)):
            with self.assertRaises(ValueError):
                b.unpack(blob,0,0)

    def test_contrast_and_mapping(self):
        for i in a.INDEX:
            self.assertEqual(sum(a.ask_high(i,j) for j in range(4)),2)
            for j in range(4):
                for truth in (False, True):
                    self.assertEqual(b.response(b'fake',truth,i,j)[-1:] == b'H', a.ask_high(i,j)==truth)
        with self.assertRaises(ValueError):
            b.response(b'fake',1,0,0)

    def test_blocks(self):
        tape = struct.pack('<7f',*[.5]*7)*280
        for end in (150,210):
            x,y = [a.override(tape,end,h) for h in (True,False)]
            self.assertNotEqual(a.proof(x),a.proof(y))
            for t in range(280):
                k = t*28
                self.assertEqual(x[k:k+24],y[k:k+24])
                self.assertEqual(x[k:k+24],bytes(24) if end <= t < end+10 else tape[k:k+24])
                self.assertEqual(x[k+24:k+28]!=y[k+24:k+28],end <= t < end+40)

    def test_collision(self):
        known = {k:set() for k in ('key','packet','header')}
        k = b.unpack(fake(0,3,1)+fake(0,3,2),0,3)[0]
        a.register(known, k)
        for field in k:
            with self.assertRaises(ValueError):
                a.register(known,{n:v if n==field else '0'*64 for n,v in k.items()})

    def test_opportunities(self):
        def outcome(ok):
            return dict(strict=ok,tolerant=ok,nominal20=True,events=[],regrasp=False,lost_after_done=False)
        rows = [dict(hold=x,live=outcome(x),inverse=outcome(y),answer=True,correct=y)
                for x in (True,False) for y in (True,False)]
        c = a.counts(rows)
        self.assertEqual([c[k] for k in ('selected_only','missed','both','neither')],[1]*4)
        self.assertIsNone(c['live']['window']['high_loss_rate'])
        self.assertEqual(c['always_hold_strict'],3)
        self.assertEqual(c['live']['nominal_only'],2)
        with self.assertRaises(ValueError):
            a.summarize([0],[])

    def test_prefix_mismatch(self):
        def unit(inverted):
            return dict(trace=dict(blocks=[dict(packet=str(t)) for t in range(28)]),
                        blocks=[dict(axes=t,grip=inverted and 15<=t<19) for t in range(28)],
                        record=dict(signals=list(range(280))))
        x,y = unit(False),unit(True)
        self.assertEqual(a.paired((x,y),list(range(280)),150),['10','15'])
        y['trace']['blocks'][15]['packet']='wrong'
        with self.assertRaises(ValueError):
            a.paired((x,y),list(range(280)),150)
        y = unit(True)
        y['blocks'][17]['axes']=9
        with self.assertRaises(ValueError):
            a.paired((x,y),list(range(280)),150)


if __name__ == '__main__':
    unittest.main()
