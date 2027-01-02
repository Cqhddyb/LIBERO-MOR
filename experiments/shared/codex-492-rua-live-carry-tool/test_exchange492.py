"""Participant boundary tests with invented frames, pose and replies only."""
from pathlib import Path
import struct
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import physical492 as w
from plan492 import tool, digest, sha, read, save, panel, peer, verify_turn, query


def mock(value,row,hand,frames,live):
    job = query(row,hand['views'],hand['um'],live)
    fixture = read(panel.prev.MODEL/'gate.json')
    ids, = [x['generated'] for x in fixture['checks'][:4] if x['text'] == peer.src.enc({'feedback':value}).decode()]
    return dict(packet=sha(peer.wire.packet(job['text'],frames)),header=job['header'],value=value,
                input_tokens=digest('invented'),output_tokens=digest(ids),generated=len(ids),
                response=digest({'feedback':value}),length=100,ns=50,wait_ns=100)


class Boundary(unittest.TestCase):
    def setUp(self):
        self.box = TemporaryDirectory()
        self.addCleanup(self.box.cleanup)
        self.folder = Path(self.box.name)
        self.seen = dict(header=set(),packet=set(),key=set())
        self.frames = [bytes([n])*(256*256*3) for n in (1,2,3)]
        self.samples = struct.pack('<6f',0,0,.2,0,.03,.2)
        self.row = dict(positive=True,branches=[dict(index=1,role=0,proof=dict(prefix=digest(0))) for _ in range(2)])
        self.hand = dict(views=list(map(sha,self.frames)),prefix_states=digest(1),prefix_commands=digest(0),
                         observations=sha(self.samples),um=tool.hand_um(self.samples))
        w.put(self.folder/'frames.bin',b''.join(self.frames))
        w.put(self.folder/'eef.bin',self.samples)
        save(self.folder/'hand.json',self.hand)

    def test_live_boolean_is_binding(self):
        t = mock(True,self.row,self.hand,self.frames,True)
        save(self.folder/'live.json',t)
        save(self.folder/'go',digest([self.row,self.hand,t]))
        self.assertFalse(w.decision(self.folder,self.row,self.hand))  # Contrary to the tool's threshold!
        with self.assertRaises(ValueError):
            w.decision(self.folder,self.row,dict(self.hand,um=65000))

    def test_substitution_and_duplicate(self):
        t = mock(True,self.row,self.hand,self.frames,False)
        with self.assertRaises(ValueError):
            verify_turn(self.row,self.hand,True,t,dict(header=set(),packet=set(),key=set()))
        self.assertFalse(verify_turn(self.row,self.hand,False,t,self.seen))
        with self.assertRaises(ValueError):
            verify_turn(self.row,self.hand,False,t,self.seen)

    def test_polarity(self):
        row = dict(self.row,positive=False)
        t = mock(True,row,self.hand,self.frames,True)
        self.assertTrue(verify_turn(row,self.hand,True,t,self.seen))
        with self.assertRaises(ValueError):
            verify_turn(self.row,self.hand,True,t,dict(header=set(),packet=set(),key=set()))

    def test_camera_order(self):
        self.assertEqual(w.handoff(self.folder,self.row),(self.hand,self.frames))
        (self.folder/'frames.bin').write_bytes(b''.join(self.frames[::-1]))
        with self.assertRaises(ValueError):
            w.handoff(self.folder,self.row)

    def test_hidden_coordinate_swap_even_at_same_distance(self):
        (self.folder/'eef.bin').write_bytes(struct.pack('<6f',0,0,.2,.03,0,.2))
        with self.assertRaises(ValueError):
            w.handoff(self.folder,self.row)


if __name__ == '__main__':
    unittest.main()
