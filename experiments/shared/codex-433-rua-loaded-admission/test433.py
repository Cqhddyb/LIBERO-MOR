"""Virtual clock failure injection only."""
from pathlib import Path
import sys
from threading import Event
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parent))
from load433 import receiver as r


class Fake:
    def __init__(self,lag=0,duration=1):
        self.t,self.calls = 0,0
        self.lag,self.duration = lag,duration
        self.sink = r.Receiver(self,{},self.advance,Event(),lambda:self.t)
        self.sink.writer = 'hold'

    def until(self,due):
        self.t = due+self.lag

    def advance(self,cmd):
        self.calls += 1
        if self.duration is None:
            raise RuntimeError('no acknowledgment')
        self.t += self.duration
        return {}

    def astype(self,*args,**kwargs):
        return self

    def copy(self):
        return self

    def tobytes(self):
        return bytes(28)


class Receiver(unittest.TestCase):
    def test_edges(self):
        for lag,duration,kind in ((r.STEP,1,'not_written'),(r.STEP-1,1,'confirmed_late'),
                                  (0,r.STEP+1,'confirmed_late'),(0,None,'unknown')):
            f = Fake(lag,duration)
            with self.assertRaises(r.Miss) as cm:
                f.sink.receive(f)
            self.assertEqual(r.validate_miss(cm.exception.receipt)['kind'],kind)
            with self.assertRaises(ValueError):
                f.sink.receive(f)
            self.assertEqual(f.calls,int(kind!='not_written'))

    def test_final_slot(self):
        f = Fake(duration=r.STEP-1)
        for _ in range(r.N):
            f.sink.receive(f)
        with self.assertRaises(ValueError):
            f.sink.receive(f)
        self.assertEqual(f.calls,r.N)

    def test_last_grant_timeout(self):
        f = Fake()
        f.sink.writer = 'skill'
        for _ in range(279):
            f.sink.receive(f)
        f.duration = r.STEP
        with self.assertRaises(r.Miss) as cm:
            f.sink.receive(f)
        failure = cm.exception.receipt
        self.assertEqual(r.validate_miss(failure)['qualified_prefix'],279)
        with self.assertRaises(ValueError):
            r.validate_miss(dict(failure,confirmed=None))
        with self.assertRaises(ValueError):
            r.validate_miss(dict(failure,prior_writes=[]))


if __name__=='__main__':
    unittest.main()
