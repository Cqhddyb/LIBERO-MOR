from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import external_projection as projection


class Compact(unittest.TestCase):
    def test_two_recorded_bundles(self):
        for name in ('smoke','motion_smoke'):
            doc = projection.project(HERE/name)
            card, stages = projection.rebuild(doc)
            self.assertEqual(card['card_sha256'],doc['card_sha256'])
            self.assertEqual(stages['by_probe']['C2_rebind']['strict20_then_terminal_loss'],1)
            self.assertEqual(doc['exact_cpu'],2)
            self.assertNotIn('Put the bowl',str(doc))
            self.assertNotIn('latencies',str(doc))

    def test_fail_closed(self):
        d = projection.project(HERE/'smoke')
        for mutation in (dict(rows=d['rows'][::-1]),dict(exact_cpu=1),dict(card_sha256='0'*64),
                         dict(stages_sha256='a'*64),dict(rows=d['rows']*2),dict(run=dict(d['run'],official=True))):
            with self.assertRaises(ValueError):
                projection.rebuild(dict(d,**mutation))

    def test_recompute_after_row_checksum_change(self):
        d = projection.project(HERE/'smoke')
        d['rows'][0][3] = not d['rows'][0][3]  # other_run3
        d['ordered_rows_sha256'] = projection.v.canonical_json_sha256(d['rows'])
        with self.assertRaisesRegex(ValueError,'differ'):
            projection.rebuild(d)
