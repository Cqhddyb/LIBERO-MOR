"""Offline reader checks. Mutate temporary copies only; never access policy or simulator objects."""
import gzip
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import card252 as main
import independent252 as solo

PUBLISHED = '31659a6b799f94fb4f992769747dc3edb931a93fb7a59049f308968c56502bb5'


class Sealed(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)
        for name in ['plan.json','tapes.json','card.json','independent252.py','control.json.gz','pilot.json.gz',
                     *(f'shard{i}.json.gz' for i in range(6))]:
            shutil.copyfile(main.HERE/name,self.path/name)

    def test_standalone_without_other_files(self):
        out = subprocess.check_output([sys.executable,'-B','-I','-S','independent252.py'],cwd=self.path)
        self.assertEqual(out.decode().strip(),'standalone verified '+PUBLISHED)
        self.assertEqual(main.digest(main.verified()),PUBLISHED)

    def test_same_number_of_entries_cannot_hide_swaps_or_duplicates(self):
        p = self.path/'shard4.json.gz'
        rows = solo.parse(gzip.decompress(p.read_bytes()))
        for altered in ([rows[1],rows[0],*rows[2:]], [rows[0],*rows[:-1]]):
            p.write_bytes(gzip.compress(solo.canonical(altered)))
            self.assert_rejected()

    def assert_rejected(self):
        with self.assertRaises(ValueError):
            solo.complete(self.path)
        with self.assertRaises(ValueError):
            main.accepted(self.path,main.SHARDS)

    def test_missing_or_extra_batch(self):
        item = self.path/'shard2.json.gz'
        extra = self.path/'unexpected.json.gz'
        shutil.copyfile(item,extra)
        self.assert_rejected()
        extra.unlink()
        item.unlink()
        self.assert_rejected()

    def test_same_sr_different_successful_controls(self):
        doc = solo.complete(self.path)
        self.assertIsNone(doc['full_score'])
        self.assertEqual((doc['paired_starts'],doc['quantized'],doc['policy_calls']),(63,252,0))
        for name,passed,swaps in [('tbd',8,2),('molmo',13,1)]:
            result = doc['by_source'][name]
            self.assertEqual(result['by_mode']['f32']['counts']['strict'],passed)
            self.assertEqual(result['by_mode']['q7']['counts']['strict'],passed)
            cells = result['vs_original']['q7']['paired']['strict']
            self.assertEqual((cells['left_only'],cells['right_only'],cells['both']),(swaps,swaps,passed-swaps))
            self.assertEqual(sum(cells[k] for k in ('left_only','right_only','both','neither')),63)


if __name__=='__main__':
    unittest.main()
