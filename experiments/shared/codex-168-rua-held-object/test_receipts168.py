from copy import deepcopy
import unittest

import card168 as c


class Receipts(unittest.TestCase):
    def test_gate(self):
        a,_=c.load()
        for field in ('tokens','packet','answer','prompt'):
            bad=deepcopy(a)
            bad['8b']['calls'][0][field]=None
            with self.assertRaises(ValueError):
                c.x.pilots(bad)

    def test_coverage_and_marginals(self):
        a,b=c.load()
        results=c.check()['results']
        for m,data in results.items():
            self.assertEqual((data['questions'],data['input_tokens'],data['new_physical_trials']),(162,38232,0))
            self.assertEqual(sum(r['answer']=='INVALID' for r in a[m]['rows']+b[m]['rows']),0)
            for name,d in data['splits'].items():
                self.assertEqual((d['states'],d['pairs']),c.panel.SPLITS[name])
                for label,n in [('identify',2),('action',4)]:
                    counts=d['gray_to_rgb'][label]
                    self.assertEqual(sum(counts.values()),n*d['states'])
                    self.assertEqual(counts['gained']+counts['both'],d['rgb'][label]['correct']['n'])
                    self.assertEqual(counts['lost']+counts['both'],d['gray'][label]['correct']['n'])
                    self.assertEqual(d['gray'][label]['both_images']['n'],0)
                    self.assertEqual(d['rgb'][label]['both_images']['d'],d['pairs']*n)

    def test_main_table_contrast(self):
        data=c.check()['results']['2b']['splits']['main']
        self.assertEqual(data['rgb']['identify']['correct'],c.panel.fraction(12,12))
        self.assertEqual(data['rgb']['action']['both_images'],c.panel.fraction(0,8))
        self.assertEqual(len(data['unpaired']),2)
