"""No model, simulation, device query or physical probe."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[3]/'scripts'))
import vla_diag_rua_capacity as c
from vla_diag_rua_capacity import GIB, SECOND


def row(t,free=15*GIB):
    return dict(at_ns=t*SECOND,memory_bytes=free,disk_bytes=21*GIB,stop=False)


def start():
    return [row(0),row(3),row(6)]


class Fixture:
    def __init__(self):
        self.time,self.free,self.stop,self.delay = 0,15*GIB,False,0
        self.receipts = []
        self.guard = c.Guard(Path.cwd(),self.save,probe=self.probe,clock=lambda:self.time,sleep=self.sleep)

    def save(self,raw):
        self.receipts.append(raw)
        self.time += self.delay

    def sleep(self,t):
        self.time += round(t*SECOND)

    def probe(self,*_):
        return dict(at_ns=self.time,memory_bytes=self.free,disk_bytes=22*GIB,stop=self.stop)


class Tests(unittest.TestCase):
    def test_strict(self):
        for phase,k,bound in [('start',0,14),('open',0,12.5),('open',3,9.5),('control',4,8.5),('replay',0,10)]:
            for extra in (-1,0,1):
                data = start() if phase=='start' else [row(6)]
                data[0]['memory_bytes'] = int(bound*GIB)+extra
                doc = c.evaluate(phase,k,data,6*SECOND)
                self.assertEqual(doc['veto'],extra<=0)
                self.assertFalse(doc['issued'])
                self.assertIsNone(doc['score'])

    def test_separate_reasons(self):
        data = start()
        data[0].update(memory_bytes=0,disk_bytes=20*GIB,stop=True)
        self.assertEqual(c.evaluate('start',0,data,6*SECOND)['reasons'],['disk_bytes_low','memory_bytes_low','stop'])
        data[0].update(memory_bytes=True,disk_bytes=None,stop=0)
        self.assertEqual(c.evaluate('start',0,data,6*SECOND)['reasons'],
                         ['disk_bytes_unavailable','memory_bytes_unavailable','stop_unavailable'])

    def test_gap_future_repeat_and_short(self):
        for times in ((0,3,3),(0,3,5),(0,4,11),(4,3,6),(0,3,7),(0,6),()):
            self.assertTrue(c.evaluate('start',0,list(map(row,times)),6*SECOND)['veto'])
        self.assertEqual(c.evaluate('start',0,start(),7*SECOND)['reasons'],['stale'])

    def test_malformed(self):
        for stage,k in [('open',4),('start',False),('control',3),('replay',1),('start',-1)]:
            self.assertRaises(ValueError,c.limits,stage,k)
        self.assertRaises(ValueError,c.evaluate,'control',4,[dict(row(0),path='not allowed')],0)

    def test_no_reentry(self):
        f = Fixture()
        f.free = 12*GIB
        with self.assertRaises(c.Refused) as bad:
            f.guard.check('start',0)
        self.assertEqual(bad.exception.receipt['reasons'],['memory_bytes_low'])
        f.free = 32*GIB
        self.assertRaises(ValueError,f.guard.check,'start',0)
        self.assertEqual(len(f.receipts),1)

    def test_early_stop(self):
        f = Fixture()
        f.stop = True
        with self.assertRaises(c.Refused) as bad:
            f.guard.check('start',0)
        self.assertEqual(bad.exception.receipt['reasons'],['sample_count','stop'])
        self.assertEqual(f.time,0)

    def test_four_uninterrupted_worlds(self):
        f = Fixture()
        f.guard.check('start',0)
        for k in range(4):
            f.free -= GIB
            f.guard.check('open',k)
        f.guard.check('control',4)
        for _ in range(4):
            f.guard.check('replay',0)
        self.assertEqual(len(f.receipts),10)
        self.assertRaises(ValueError,f.guard.check,'replay',0)

    def test_midway_pressure(self):
        f = Fixture()
        f.guard.check('start',0)
        f.guard.check('open',0)
        f.free = 9*GIB
        self.assertRaises(c.Refused,f.guard.check,'open',1)
        self.assertRaises(ValueError,f.guard.check,'open',2)

    def test_stale_at_sink(self):
        f = Fixture()
        f.delay = SECOND
        self.assertRaises(ValueError,f.guard.check,'start',0)
        self.assertRaises(ValueError,f.guard.check,'open',0)

    def test_offline_drift(self):
        doc = c.evaluate('start',0,start(),6*SECOND)
        pin = c.pin(doc)
        self.assertEqual(c.verify(doc,pin),doc)
        doc['issued'] = True
        self.assertRaises(ValueError,c.verify,doc,pin)
        self.assertRaises(ValueError,c.verify,doc,c.pin(doc))


if __name__=='__main__':
    unittest.main()
