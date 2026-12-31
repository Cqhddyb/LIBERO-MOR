"""Route, invalid fallback, stop and duplicate key checks with synthetic bytes only."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[3]/'scripts'))
import vla_diag_rua_midreach_live as live
from vla_diag_rua_midreach_host import pin,sha


class Value:
    def __init__(self,n):
        self.n = n

    def tobytes(self):
        return bytes([self.n])*28


class Fake:
    def __init__(self,choice):
        self.choice = choice
        self.ticks = []

    def state(self):
        return 'a'*64

    def observe(self,t,read):
        self.ticks.append(t)
        read()
        return self.choice


def proposal(m,role,dy):
    for t in range(280):
        yield Value(int(t>=16 and dy!=0))


class TestSchedule(unittest.TestCase):
    def test_guard(self):
        with TemporaryDirectory() as parent:
            root = Path(parent)
            live.ticket(root,'e'*64)
            with self.assertRaises(FileExistsError):
                live.ticket(root,'e'*64)
            (root/'STOP').touch()
            with self.assertRaises(ValueError):
                live.ticket(root,'2'*64)
            with self.assertRaises(ValueError):
                live.ticket(root,'bad key')

    def test_use_feedback_after_sixteen(self):
        q = 0,0,'a'
        contact = [sha(bytes(28)),'a'*64]
        expected = dict(first12=pin([contact]*12),first16=pin([contact]*16),resume='a'*64)
        c = {q:dict(keep=dict(trace=expected))}
        for b in (0,1):
            f = Fake(('keep','redirect')[b])
            reads = []
            with patch.object(live.ref,'path',proposal),patch.object(live.ref,'intervene',return_value={}), \
                 patch.object(live.host,'controls',return_value=c):
                stream,tr = live.trajectory(f,q,f,lambda:reads.append(True),lambda:None)
                values = [v.n for v in stream]
            self.assertEqual(values,[0]*16+[b]*264)
            self.assertEqual(f.ticks,[12,16])
            self.assertEqual(reads,[True,True])
            self.assertEqual(tr['command17'],sha(bytes([b])*28))

    def test_stop_on_prefix_drift(self):
        q = 0,0,'a'
        f = Fake('keep')
        c = {q:dict(keep=dict(trace=dict(first12='e'*64)))}
        with patch.object(live.ref,'path',proposal),patch.object(live.ref,'intervene',return_value={}), \
             patch.object(live.host,'controls',return_value=c):
            stream,_ = live.trajectory(f,q,f,lambda:None,lambda:None)
            with self.assertRaises(ValueError):
                list(stream)
            self.assertEqual(f.ticks,[12])


if __name__=='__main__':
    unittest.main()
