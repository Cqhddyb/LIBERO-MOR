import unittest

import dev155 as d


class Roster(unittest.TestCase):
    def test_fixed_requests(self):
        self.assertEqual(d.sha(d.encode([m for *_, m in d.roster()])),
                         '7220ddc20c588a6d43a056f55ca8265fea86083841633faaeda21f2b50f88ca4')

    def test_disjoint(self):
        old = {s.id for s, _ in d.geom.panels()}
        rows = d.roster()
        self.assertFalse(old & {s.id for s, *_ in rows})
        self.assertEqual(rows[0][0], rows[7][0])
        self.assertEqual(rows[2][0], rows[6][0])
        self.assertEqual(len({m['request_id'] for *_, m in rows}), 8)

    def test_missing(self):
        with self.assertRaises(ValueError):
            d.verify([])
