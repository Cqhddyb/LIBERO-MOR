"""No leases, processes, trial inputs or host access."""
from pathlib import Path
from threading import Event
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
from deadline459 import Deadline, Watchdog


class Supervision(unittest.TestCase):
    def setUp(self):
        self.t = 0
        self.d = Deadline(20,10,6,lambda:self.t)

    def test_cannot_revive_expired_permission(self):
        self.t = 5
        self.d.check(12)
        self.t = 6
        self.assertRaises(TimeoutError,self.d.confirm,5)
        self.assertRaises(TimeoutError,self.d.check,30)

    def test_monitor_cannot_renew_work(self):
        for self.t in (4,8):
            self.d.confirm(self.t)
        self.t = 10
        self.assertRaisesRegex(TimeoutError,'stalled',self.d.check,8)

    def test_absolute_cap(self):
        for self.t in (4,8,12,16):
            self.d.confirm(self.t)
            self.d.check(10)
        self.t = 20
        self.assertRaisesRegex(TimeoutError,'service deadline',self.d.check)

    def test_old_sample(self):
        self.t = 4
        self.d.confirm(3)
        self.assertRaises(TimeoutError,self.d.confirm,2)
        self.assertRaises(TimeoutError,self.d.confirm,4)

    def test_interrupt_during_unresponsive_watch_and_pipe(self):
        entered,abort,wake = Event(),Event(),Event()
        calls = []
        def allow():
            calls.append(1)
            if len(calls)>1:
                entered.set()
                wake.wait(2)
            return True
        with self.assertRaises(TimeoutError):
            with Watchdog(self.d,allow,lambda:None,abort.set,.02,.005):
                self.assertTrue(entered.wait(1))
                self.t = 7
                try:
                    self.assertTrue(abort.wait(1))
                finally:
                    wake.set()

    def test_stop_and_regular_exit(self):
        abort = Event()
        with Watchdog(self.d,lambda:True,lambda:None,abort.set):
            self.d.check(3)
        self.assertFalse(abort.is_set())
        with self.assertRaises(OSError):
            with Watchdog(self.d,lambda:True,lambda:None,abort.set):
                raise OSError('lost pipe')
        self.assertTrue(abort.is_set())

    def test_reject_implicit_permission(self):
        with self.assertRaises(ValueError):
            with Watchdog(self.d,lambda:None,lambda:None,lambda:None):
                self.fail('must never run')


if __name__=='__main__':
    unittest.main()
