"""Do not equate cell-specific exposures, seed attempts and unique source inits."""
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import dev_pairing as d


class PairabilityTest(unittest.TestCase):
    def test_coverage_uses_task_and_source_and_cell(self):
        rows = [[1, 2, c, 10] for c in d.CELLS] + [[0, 2, 'original_A', 14], [1, 2, 'original_A', 20]]
        ids, r = d.coverage(rows)
        self.assertEqual(ids, {(1, 2), (0, 2)})
        self.assertEqual(r['unique_task_init_cell'], 5)
        self.assertEqual(r['duplicate_task_init_cell'], 1)
        self.assertEqual(r['complete_quartets'], 1)
        self.assertEqual(r['matched_layouts_by_target'], dict(A=1, B=1))

    def test_disjoint_cells_are_not_pairs(self):
        _, r = d.coverage([[1, idx, c, 10] for idx, c in enumerate(d.CELLS)])
        self.assertEqual(r['matched_layouts_by_target'], dict(A=0, B=0))
        self.assertEqual(r['complete_quartets'], 0)
        for task in [0, 2, 3, 7, 8, 9]:
            with self.assertRaises(ValueError):
                d.coverage([[task, 2, 'swapped_B', 50]])

    def test_rebuild_original_projection(self):
        report = json.loads((d.HERE / 'dev_pairing.json').read_bytes())
        data = d.summarize(report['rows'])
        self.assertEqual(data, report['summary'])
        self.assertEqual((data['common_source_inits'], data['union_source_inits']), (31, 39))
        for name, count, complete in [(d.SWAP, 32, 8), (d.DROP, 38, 2)]:
            r = data['pools'][name]
            self.assertFalse(r['every_task_has_quartet'])
            self.assertEqual((r['all']['unique_task_init'], r['by_task']['1']['complete_quartets']), (count, complete))
        report['rows'][d.SWAP].pop()
        with self.assertRaises(ValueError):
            d.summarize(report['rows'])
