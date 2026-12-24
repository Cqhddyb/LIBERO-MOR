"""Regression tests with inert fixtures, no private inputs or simulation."""
import hashlib
import io
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prefix_inputs as gates


class PrefixInputsTest(unittest.TestCase):
    def test_skip_opaque_records(self):
        sample = ['t' + str(i) for i in range(40)]
        blob = (json.dumps(sample, indent=2) + '\n').encode()
        ranges = {}
        for i in (20, 26, 28):
            line = ('  "' + sample[i] + '",\n').encode()
            ranges[i] = (blob.index(line), len(line))
            sample[i] = None

        class Guard(io.BytesIO):
            def readline(self, limit=-1):
                start = self.tell()
                data = super().readline(limit)
                if any(start < p + n and self.tell() > p for p, n in ranges.values()):
                    raise AssertionError('opaque row was read')
                return data

        pin = hashlib.sha256(json.dumps(sample).encode()).hexdigest()
        with patch.object(gates, 'SKIP', ranges), patch.object(gates, 'LABELS', pin):
            self.assertEqual(gates.labels(Guard(blob)), [s or '' for s in sample])
            with self.assertRaises(ValueError):
                gates.labels(Guard(blob.replace(b't12', b'u12')))

    def test_positive_list_preserves_order(self):
        ids = np.array([4, 4, 9, 3, 3, 4])
        ends = np.array([2, 2, 3, 5, 5, 6])
        self.assertEqual(gates.allowed_indices(ids, ends, [3, 4]).tolist(), [0, 1, 3, 4, 5])

    def test_fail_closed_on_episode_crossing_or_bad_end(self):
        for ends in ([3, 3, 3], [1, 1, 2], [2, 2, 4]):
            with self.assertRaises(ValueError):
                gates.allowed_indices(np.array([1, 1, 2]), np.array(ends), [1])


if __name__ == '__main__':
    unittest.main()
