"""Stopped-batch scope and data binding; no policy call or simulator."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parent))
import audit_tape339 as a


class TapeScope(TestCase):
    def test_distinct_end_of_prefix(self):
        jobs = a.m.tickets()
        self.assertEqual(a.contract()['stopped_at'], jobs[13]['key'])
        self.assertEqual(a.TAG, jobs[13]['id'])
        self.assertEqual(len(jobs[14:]),50)
        self.assertEqual(a.SUFFIX, a.pin(jobs[14:]))
        self.assertEqual(len({j['key'] for j in jobs}),64)
        with patch.object(a,'KEY',jobs[14]['key']), self.assertRaises(ValueError):
            a.contract()

    def test_no_acceptance_of_partial_or_replaced_receipts(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()/'original'
            root.mkdir()
            self.assertEqual(a.location(root).parent, root.parent)
            with self.assertRaises(ValueError): a.check(root)
            with self.assertRaises(ValueError): a.collect(root)
            self.assertFalse(a.location(root).exists())
            f = root/'tape.npy'
            np.save(f,np.zeros((280,7),dtype='<f4'),allow_pickle=False)
            self.assertNotEqual(a.sha(f), a.FILES['tape'])
            with self.assertRaises(ValueError): a.check(root)
            self.assertFalse(a.location(root).exists())
