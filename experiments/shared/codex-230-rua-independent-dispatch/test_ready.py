"""No simulator, third-party packages or sleeps needed for the scheduler checks."""
from dataclasses import replace
from pathlib import Path
import sys
from threading import Event
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[3]/'scripts'))
from vla_diag_rua_ready import Endpoint, Question, ReadyWave


def slot(name, calls):
    q = Question(name, 'episode-' + name, 240, 'release', '0'*64, ('RETRY','RETRACT'), 100)
    return Endpoint(name, q.episode, lambda:q, lambda:'RETRY', lambda:q,
                    lambda binding,answer:calls.append((binding.episode,answer)))


class Schedule(unittest.TestCase):
    def setUp(self):
        self.calls = []
        self.a, self.b = (slot(n,self.calls) for n in ('a','b'))
        self.t = 5

    def wave(self,*jobs):
        return ReadyWave(jobs,clock=lambda:self.t)

    def test_no_receive_or_query_barrier(self):
        # B's dispatch is the only event that can let A get its observation/answer.
        for method in ('receive','query'):
            released = Event()
            def slow():
                self.assertTrue(released.wait(3), 'fast lane blocked by slow peer')
                return getattr(self.a,method)()
            def send(q,x):
                self.b.deliver(q,x)
                released.set()
            first = replace(self.a,**{method:slow})
            second = replace(self.b,deliver=send,query=lambda:'RETRACT')
            logs = self.wave(first,second).run()
            self.assertEqual([v.question.slot for v in logs],['a','b'])
            self.assertEqual(self.calls,[('episode-b','RETRACT'),('episode-a','RETRY')])
            self.calls.clear()

    def test_collisions(self):
        for b in (self.a,replace(self.b,episode=self.a.episode),replace(self.b,slot='a')):
            with self.assertRaises(ValueError):
                self.wave(self.a,b)

    def test_no_retry_even_if_unknown(self):
        def uncertain(q,word):
            self.a.deliver(q,word)
            raise ConnectionError('no acknowledgement')
        host = self.wave(replace(self.a,deliver=uncertain))
        with self.assertRaises(ConnectionError):
            host.run()
        with self.assertRaises(ValueError):
            host.run()
        self.assertEqual(self.calls,[('episode-a','RETRY')])

    def test_missing_and_invalid(self):
        for bad in ('DONE',None,1):
            receipt, = self.wave(replace(self.a,query=lambda:bad)).run()
            self.assertEqual(receipt.status,'invalid')
            self.assertIsNone(receipt.sent)
        self.assertFalse(self.calls)

    def test_late(self):
        def expire():
            self.t = 100
            return 'RETRY'
        receipt, = self.wave(replace(self.a,query=expire)).run()
        self.assertEqual((receipt.status,receipt.returned,receipt.sent),('late',100,None))
        receipt, = self.wave(replace(self.b,query=lambda:self.fail('asked late'))).run()
        self.assertIsNone(receipt.submitted)
        self.assertFalse(self.calls)

    def test_retired(self):
        for job in (replace(self.a,receive=self.b.receive),replace(self.a,current=self.b.current),
                    replace(self.a,receive=lambda:replace(self.a.receive(),deadline_ns=None))):
            with self.assertRaises(ValueError):
                self.wave(job).run()
        current = iter([self.a.receive(),replace(self.a.receive(),tick=260)])
        with self.assertRaises(ValueError):
            self.wave(replace(self.a,current=lambda:next(current))).run()
        self.assertFalse(self.calls)

    def test_backwards(self):
        def rollback():
            self.t = 2
            return 'RETRY'
        with self.assertRaises(ValueError):
            self.wave(replace(self.a,query=rollback)).run()
        self.assertFalse(self.calls)

    def test_one_use(self):
        host = self.wave(self.a)
        self.assertEqual(host.run()[0].status,'sent')
        with self.assertRaises(ValueError):
            host.run()
        self.assertEqual(self.calls,[('episode-a','RETRY')])


if __name__=='__main__':
    unittest.main()
