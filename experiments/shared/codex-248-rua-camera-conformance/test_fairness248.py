import sys
from pathlib import Path
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parent))
import fairness248 as f


class CameraAudit(unittest.TestCase):
    def test_disjoint_splits_not_repeated_reads(self):
        panels = f.checked()
        self.assertEqual([a['overall']['pairs'] for a,_ in panels],[4,16])
        for a,b in panels:
            self.assertEqual(a['overall']['pairs']*232,b['totals']['requests'])
            self.assertIsNone(b['observed_leak_rate'])

    def test_missing_counter(self):
        def missing(path):
            if path==f.counter.HERE/'transfer.json':
                raise FileNotFoundError(path)
            return f.counter.read(path)
        with patch.object(f,'read',missing),self.assertRaises(FileNotFoundError):
            f.checked()

    def test_reordered_routes(self):
        def swap(path):
            value = f.read(path)
            if path==f.counter.PREVIOUS/'transfer.json.gz':
                value['pairs'].reverse()
            return value
        with patch.object(f.counter,'read',swap),self.assertRaisesRegex(ValueError,'incomplete pair'):
            f.checked()

    def test_different_published_counter(self):
        def changed(path):
            value = f.counter.read(path)
            if path==f.counter.HERE/'pilot.json':
                value['totals']['extra_visible'] += 1
            return value
        with patch.object(f,'read',changed),self.assertRaisesRegex(ValueError,'different hypothetical'):
            f.checked()


if __name__=='__main__':
    unittest.main()
