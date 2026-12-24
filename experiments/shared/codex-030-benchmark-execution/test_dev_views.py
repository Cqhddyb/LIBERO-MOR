import sys
from pathlib import Path
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import dev_views as v


class InputTests(unittest.TestCase):
    def setUp(self):
        self.rows = []
        for (t, i), starts in v.reference().items():
            cells = [[[h, h, h, 'a'*64, [2, 1], None] for _ in 'AB'] for h in starts]
            self.rows.append(dict(task=t, init=i, records=cells, changed_pixels=[13, 14]))

    def test_visibility_abstention_and_mismatch(self):
        s = v.summarize(self.rows)
        self.assertTrue(s['eligible_input'])
        self.assertEqual(s['views'][v.VIEWS[0]]['both_visible'], 180)
        self.assertIsNone(s['views'][v.VIEWS[1]]['min_target_pixels'])
        self.rows[4]['records'][0][1][2] = 'f'*64
        self.assertFalse(v.summarize(self.rows)['eligible_input'])

    def test_state_and_swap(self):
        r = self.rows[0]['records']
        r[0][1][0] = 'c'*64
        self.assertEqual(v.summarize(self.rows)['checks']['matched_start'], 359)
        r[0][1][0] = r[0][0][0]
        for a in r[1]:
            a[1] = r[0][0][1]
        with self.assertRaises(ValueError):
            v.summarize(self.rows)
        self.rows[0]['changed_pixels'][0] = 0
        self.assertFalse(v.summarize(self.rows)['eligible_input'])

    def test_scope_counts(self):
        for bad in (self.rows[1:], self.rows + [self.rows[0]]):
            with self.assertRaises(ValueError):
                v.summarize(bad)
        self.rows[2]['records'][1][1][4] = [65535, 2]
        with self.assertRaises(ValueError):
            v.summarize(self.rows)

    def test_exposure_null_vs_invisible(self):
        import dev_visibility as m
        groups = [dict(task=t, init=i, pixels=[[[[0, 3], [2, 3]] for _ in 'AB'] for _ in range(2)])
                  for t, i in m.baseline()]
        groups[0]['pixels'][0][1][0] = None
        groups[1]['pixels'][0][1][1] = [3, 2]
        result = m.summarize(groups)['views']
        self.assertEqual([result[k]['aligned'] for k in v.VIEWS], [179, 179])
        self.assertEqual([result[k]['both_visible'] for k in v.VIEWS], [0, 179])
        with self.assertRaises(ValueError):
            m.summarize(groups[1:])
