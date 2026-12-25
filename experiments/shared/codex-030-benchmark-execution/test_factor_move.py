"""Synthetic 07c3 stop receipts and 07c4 scheduling checks; no private data."""
from argparse import Namespace
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import factor_move as move


class Relocation(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.args = Namespace(logs=root, prior=root/'old', out=root/'out', gpu=None, lane=None,
                              base='base', worker_python='python', report=HERE/'factor_training.json',
                              training='training')
        self.args.out.mkdir()
        (root/'inputs.sha256').write_bytes(b'fixture')
        for name, code in zip(('pre','job','part0','part1'), (0,1,143,143)):
            (root/(name+'.exit')).write_bytes(f'{code}\n'.encode())
        keys = list(move.dispatch.MIGRATED)
        for i, lane in enumerate(move.dispatch.migration_lanes()):
            lines = []
            for k in keys[i::2]+lane[:8]:
                label = ' '.join(map(str, k))
                lines.append(('RECHECK ' if k in keys else 'START ')+label)
                folder = self.args.prior/move.dispatch.folder_name(k)
                folder.mkdir(parents=True)
                (folder/'dev.jsonl').write_bytes(b'partial')
                if k in move.COMPLETED:
                    lines.append('AUDITED '+label+' '+move.COMPLETED[k])
                    for name in ('clean.jsonl','replay.json','run.json'):
                        (folder/name).write_bytes(b'fixture')
            (root/f'part{i}.log').write_bytes(('\n'.join(lines)+'\nTerminated\n').encode())
        pins = [move.digest_file(root/f'part{i}.log') for i in range(2)]
        p = patch.multiple(move, INPUTS=move.digest_file(root/'inputs.sha256'), LOGS=pins)
        p.start()
        self.addCleanup(p.stop)

    def test_copy_only_complete_and_recheck_each_end(self):
        with patch.object(move.dispatch, 'preflight'), patch.object(move.dispatch, 'recheck') as check:
            move.execute(self.args)
            self.assertEqual(check.call_count, 46)
            self.assertEqual({p.name for p in self.args.out.iterdir()},
                             {move.dispatch.folder_name(k) for k in move.COMPLETED})
            with self.assertRaisesRegex(ValueError, 'empty'):
                move.execute(self.args)

    def test_log_pin_order_stop_and_tail_required(self):
        root = self.args.logs
        log = root/'part1.log'
        source = log.read_bytes()
        for replacement in (source.replace(b'RECHECK ', b'START ', 1),
                            source.replace(b'AUDITED ', b'bad ', 1),
                            source[:source.rfind(b'START ')], source+b'START A0D0 60702 450\n'):
            log.write_bytes(replacement)
            with self.assertRaisesRegex(ValueError, 'log ID'):
                move.check_stop(root)
            with patch.object(move, 'LOGS', (move.LOGS[0], move.digest_file(log))):
                with self.assertRaisesRegex(ValueError, 'execution order'):
                    move.check_stop(root)
        log.write_bytes(source)
        (root/'part0.exit').write_bytes(b'0\n')
        with self.assertRaisesRegex(ValueError, 'exit status'):
            move.check_stop(root)

    def test_no_copy_until_all_prior_blocks_are_verified(self):
        newest = list(move.COMPLETED)[-1]
        (self.args.prior/move.dispatch.folder_name(newest)/'extra').write_bytes(b'unexpected')
        with patch.object(move.dispatch, 'preflight'), patch.object(move.dispatch, 'recheck'):
            with self.assertRaisesRegex(ValueError, 'block members'):
                move.execute(self.args)
        self.assertFalse(any(self.args.out.iterdir()))

    def test_only_three_registered_blocks_once_on_their_own_devices(self):
        a = self.args
        a.prior = None
        with patch.object(move.dispatch, 'recheck') as check, patch.object(move.dispatch, 'run_blocks') as run:
            for i in range(3):
                a.gpu = a.lane = i
                move.execute(a)
                run.assert_called_with(a, [move.PENDING[i]])
            self.assertEqual(check.call_count, 69)
            a.gpu = 1
            with self.assertRaisesRegex(ValueError, 'registered'):
                move.execute(a)
            self.assertEqual(run.call_count, 3)
        a.gpu = a.lane = 0
        with patch.object(move.dispatch, 'recheck'), patch.object(move.dispatch.subprocess, 'run') as run:
            (a.out/move.dispatch.folder_name(move.PENDING[0])).mkdir()
            with self.assertRaisesRegex(ValueError, 'reuse'):
                move.execute(a)
            run.assert_not_called()
