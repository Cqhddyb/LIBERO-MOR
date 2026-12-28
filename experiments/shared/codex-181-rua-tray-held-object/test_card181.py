from copy import deepcopy
import unittest

import card181 as c


class Archive(unittest.TestCase):
    def test_bad_pilot(self):
        first,_ = c.load()
        for key in ('input_tokens','prompt','packet','answer'):
            modified = deepcopy(first)
            modified['2b']['calls'][0][key] = None
            with self.assertRaises(ValueError):
                c.x.pilots(modified)

    def test_counts_and_disjoint_controls(self):
        a,b = c.load()
        for m,r in c.check()['results'].items():
            new = a[m]['rows']+b[m]['rows']
            self.assertEqual((r['fresh'],r['reused_gray'],r['new_physical_trials']),(216,6,0))
            self.assertEqual(len({v['packet'] for v in new+c.x.reference()[m][1]}),222)
            self.assertEqual(r['transfer']['rgb']['action']['both_images']['d'],48)
            for part in (*r['splits'].values(),r['transfer']):
                for kind,n in (('identify',2),('action',4)):
                    delta = part['gray_to_rgb'][kind]
                    self.assertEqual(sum(delta.values()),n*part['states'])
                    self.assertEqual(delta['gained']+delta['both'],part['rgb'][kind]['correct']['n'])
                    self.assertEqual(delta['lost']+delta['both'],part['gray'][kind]['correct']['n'])
                    self.assertEqual(part['gray'][kind]['both_images']['n'],0)
                    self.assertEqual(part['rgb'][kind]['both_images']['d'],part['pairs']*n)

    def test_first_button(self):
        doc = c.held.control('A',c.session)
        self.assertEqual(c.sha(c.encode(c.cli.score(doc,c.session))+b'\n'),c.FIRST)
