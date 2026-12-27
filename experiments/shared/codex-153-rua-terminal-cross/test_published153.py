from copy import deepcopy
import gzip
import json
import unittest

import card153 as c
from card153 import terminal as t


class Published(unittest.TestCase):
    def test_counts(self):
        doc = c.check()
        self.assertEqual(doc['new_model_calls'],648)
        self.assertEqual(doc['new_physical_trials'],0)
        for name,v in doc['models'].items():
            self.assertEqual(v['cost']['calls'],324)
            self.assertLessEqual(v['cost']['model_ns'],v['cost']['host_wait_ns'])
            for split,n in (('transfer',64),('dev',16)):
                section = v['card'][split]
                for mode in ('rgb','gray'):
                    panel = section[mode]
                    self.assertEqual(panel['terminal_views'],n)
                    self.assertEqual(panel['all_questions']['opportunities'],n*4)
                    self.assertEqual(panel['four_correct_on_positive']['d'],n*3//4)
                    self.assertEqual(panel['four_correct_on_negative']['d'],n//4)
                    for key in ('same_image','same_text'):
                        for axis in t.AXES:
                            self.assertEqual(panel[key][axis]['flipped']['pairs'],n*3//4)
                correct = lambda k:section[k]['all_questions']['correct_declaration']['n']
                self.assertEqual(correct('rgb')-correct('gray'),section['gained']-section['lost'])

    def test_bindings(self):
        rest = json.loads(gzip.decompress((c.HERE/'remaining.json.gz').read_bytes()))
        changed = deepcopy(rest)
        changed['8b']['calls'][0]['local_ns'] += 1
        self.assertRaises(ValueError,c.build,changed)
        self.assertRaises(ValueError,c.join,'8b',rest['2b'])
        changed['8b']['receipts'][0]['wait_ns'] = 1
        self.assertRaises(ValueError,c.join,'8b',changed['8b'])


if __name__=='__main__':
    unittest.main()
