import subprocess
import unittest
from unittest.mock import Mock, patch

from standby import available, supervise


class Standby(unittest.TestCase):
    def test_other_process_and_manual_hold(self):
        hold = Mock()
        hold.exists.return_value = True
        with patch('standby.subprocess.check_output') as smi:
            self.assertFalse(available('0', hold, 10))
            smi.assert_not_called()
            hold.exists.return_value = False
            smi.side_effect = ['12, 0', '', '600, 20', '10', '600, 20', '10\n13',
                               '12, 0', '13', '12, 30', '', 'N/A', OSError()]
            self.assertTrue(available('0', hold))
            self.assertTrue(available('0', hold, 10))
            self.assertFalse(available('0', hold, 10))
            for _ in range(4):
                self.assertFalse(available('0', hold))

    def test_interruption_then_wait_for_three_consecutive_clear_checks(self):
        task = Mock(pid=10)
        task.poll.side_effect = [None, 75]
        task.wait.return_value = 75
        done = Mock(pid=20)
        done.poll.return_value = 0
        probe = Mock(side_effect=[True, False, True, True, True, False,
                                  False, True, False, True, True, True])
        start, sleep = Mock(side_effect=[task, done]), Mock()
        self.assertEqual(supervise(probe, start, lambda: False, sleep=sleep), 0)
        self.assertEqual([c.args[0] for c in probe.call_args_list], [None]*5 + [10] + [None]*6)
        self.assertEqual([c.args[0] for c in sleep.call_args_list], [60]*4 + [300] + [60]*5)
        task.terminate.assert_called_once()
        task.kill.assert_not_called()
        self.assertEqual(start.call_count, 2)

    def test_kill_cap(self):
        task = Mock()
        task.poll.return_value = -9
        start = Mock(return_value=task)
        code = supervise(lambda pid: True, start, lambda: False, sleep=Mock())
        self.assertEqual((code, start.call_count), (137, 3))

    def test_no_retry_for_failure(self):
        task = Mock()
        task.poll.return_value = 1
        start = Mock(return_value=task)
        self.assertEqual(supervise(lambda pid: True, start, lambda: False, sleep=Mock()), 1)
        start.assert_called_once()

    def test_timeout_releases_only_child(self):
        task = Mock(pid=11)
        task.poll.side_effect = [None, -9]
        task.wait.side_effect = [subprocess.TimeoutExpired('worker', 20), -9]
        stop = Mock(side_effect=[False, False, True])
        code = supervise(lambda pid: pid is None, lambda: task, stop, samples=1, sleep=Mock())
        self.assertEqual(code, 130)
        task.kill.assert_called_once()
        task.terminate.assert_called_once()


if __name__ == '__main__':
    unittest.main()
