"""Only six specific completed blocks may be copied; broken tails never enter a new run."""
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
