"""Only preregistered blocks may be copied; broken tails never enter a new run."""
from argparse import Namespace
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import factor_dispatch as dispatch


class Prefix(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.logs = Path(tmp.name)
        self.prior = self.logs/'prior'
        self.out = self.logs/'new'
        self.out.mkdir()
        self.prior.mkdir()
        for i, schedule in enumerate(dispatch.lanes()):
            text = ''
            for key in schedule[:2]:
                text += 'AUDITED ' + ' '.join(map(str,key)) + ' ' + dispatch.PREFIX[key] + '\n'
                folder = self.prior/dispatch.folder_name(key)
                folder.mkdir()
                for name in ('dev.jsonl','clean.jsonl','replay.json','run.json'):
                    (folder/name).write_text('fixture', encoding='utf8')
            (self.logs/f'part{i}.log').write_bytes(text.encode()+b'\x00\x00\xff')
            (self.prior/dispatch.folder_name(schedule[2])).mkdir()

    def prepare(self):
        with patch.object(dispatch, 'recheck') as check:
            dispatch.prepare_prefix(HERE/'factor_training.json', self.prior, self.logs, self.out)
            self.assertEqual(check.call_count, 12)

    def test_rechecks_and_only_copies_completed_prefix(self):
        self.prepare()
        self.assertEqual({p.name for p in self.out.iterdir()}, {dispatch.folder_name(k) for k in dispatch.PREFIX})
        self.assertEqual([len(s[2:]) for s in dispatch.lanes()], [7,7,6])
        with self.assertRaisesRegex(ValueError, 'empty'):
            self.prepare()

    def test_rejects_wrong_id_and_missing_receipt(self):
        with self.assertRaisesRegex(ValueError, 'Prior run ID'):
            dispatch.recheck(None, self.prior, next(iter(dispatch.PREFIX)))
        with self.assertRaisesRegex(ValueError, 'Prior log'):
            (self.logs/'part2.log').write_bytes(b'AUDITED broken\n')
            self.prepare()
        self.assertFalse(any(self.out.iterdir()))

    def migration_source(self):
        for i, schedule in enumerate(dispatch.lanes()):
            parts = []
            for j, key in enumerate(schedule[:4]):
                label = ' '.join(map(str, key))
                parts.append(('RECHECK ' if j < 2 else 'START ') + label)
                if j == 3:
                    break
                parts.append('AUDITED ' + label + ' ' + dispatch.MIGRATED[key])
            for name in ('dev.jsonl', 'clean.jsonl', 'replay.json', 'run.json'):
                (self.prior/dispatch.folder_name(schedule[2])/name).write_bytes(b'fixture')
            (self.logs/f'part{i}.log').write_bytes(('\n'.join(parts)+'\n').encode()+b'\x00\xff')

    def test_migration_requires_exact_logs_and_rechecks_nine(self):
        self.migration_source()
        args = HERE/'factor_training.json', self.prior, self.logs, self.out
        log = self.logs/'part2.log'
        raw = log.read_bytes()
        for bad, reason in ((raw.replace(b'RECHECK ', b'START ', 1), 'execution'),
                            (raw.replace(b'AUDITED ', b'X ', 1), 'receipts')):
            log.write_bytes(bad)
            with self.assertRaisesRegex(ValueError, reason):
                dispatch.prepare_prefix(*args, migrate=True)
            self.assertFalse(any(self.out.iterdir()))
        log.write_bytes(raw)
        with patch.object(dispatch, 'recheck') as check:
            dispatch.prepare_prefix(*args, migrate=True)
            self.assertEqual(check.call_count, 18)
        self.assertEqual({p.name for p in self.out.iterdir()}, {dispatch.folder_name(k) for k in dispatch.MIGRATED})

    def test_two_queues_cover_only_the_remaining_blocks_in_order(self):
        lanes = dispatch.lanes()
        left, right = dispatch.migration_lanes()
        self.assertEqual((len(left), len(right)), (9, 8))
        self.assertEqual([*sum(zip(left, right), ()), left[-1]],
                         [s[i] for i in range(3, 9) for s in lanes if i < len(s)])
        self.assertTrue(dispatch.MIGRATED.keys().isdisjoint(left + right))
        self.assertEqual(len(set(left + right)), 17)
        with patch.object(dispatch, 'bindings'):
            for lane, gpu, resume in ((2, 2, True), (0, 1, True), (1, 1, False)):
                with self.assertRaisesRegex(ValueError, 'Migration lane'):
                    dispatch.lane(Namespace(lane=lane, gpu=gpu, migrate=True, resume_verified=resume,
                                            out=self.out, report=HERE/'factor_training.json'))
