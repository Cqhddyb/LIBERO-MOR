"""The first eight tickets are part of, not additional to, the final 350."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import run270 as r

PILOT = '6248d34a16f832755d63df6cace3e9aee7b7adba06e0e51076e3fc4d65129d77'


class Pilot(unittest.TestCase):
    def test_readback(self):
        rows = r.read(r.HERE/'pilot.json')
        self.assertEqual(len(rows),r.FIRST)
        self.assertEqual(r.sha(r.encode(rows)),PILOT)
        flags = [r.inspect(i,row) for i,row in enumerate(rows)]
        for key in ('witnessed','strict','strict20','tolerant','both_carried'):
            self.assertTrue(all(f[key] is True for f in flags))
        self.assertFalse(any(f['other_run3'] or f['lost'] for f in flags))
        self.assertEqual(len({row['physical']['states'] for row in rows}),8)
        for i,row in enumerate(rows):
            with self.assertRaises(ValueError):
                r.inspect(i^1,row)
