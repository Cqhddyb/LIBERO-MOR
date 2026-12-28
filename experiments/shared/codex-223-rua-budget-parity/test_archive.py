import unittest

import independent223 as independent
import parity223 as panel


class Archive(unittest.TestCase):
    def test_full_curve_and_example(self):
        data = panel.check('full')
        pin = panel.sha(panel.encode(data))
        self.assertEqual(pin,'55968d53bd517d456522816d96744d3161af61feb2442668f5bf4f3664b9e0cb')
        self.assertEqual(independent.check('full'),pin)
        self.assertEqual(data['groups'],panel.GROUPS)
        for k in ('140','145'):
            z = data['by_cut'][k]
            self.assertEqual(z['all']['n'],30)
            self.assertEqual(z['all']['max_disagreement']['pairs'],6 if k=='140' else 8)
            self.assertEqual(z['all']['observed_by_deadline']['14000000000']['neither'],30)
            for d in ('28000000000','120000000000'):
                self.assertEqual(z['all']['observed_by_deadline'][d]['both'],30)
        observed = panel.api.summary(data['by_cut']['145']['rows'],[25_336_000_000])
        self.assertEqual(observed['observed_by_deadline']['25336000000'],
                         dict(both=15,direct_only=4,delegated_only=4,neither=7))
