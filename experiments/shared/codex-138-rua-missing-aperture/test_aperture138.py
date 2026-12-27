import unittest

import exam138 as x
from exam138 import f


class PairTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.spec,cls.texts = f.checked()

    def test_unique(self):
        self.assertEqual(len(self.spec['inputs']),88)
        self.assertEqual([sum(v['mode']==a for v in self.spec['inputs'].values()) for a in f.ARMS],[40,40,8])
        for m in f.MODELS:
            a,b = x.group(m,'pilot'),x.group(m,'rest')
            self.assertEqual(len(a),4)
            self.assertEqual(len(set(a+b))+len(self.spec['reused'][m]),88)
            self.assertTrue(set(a+b).isdisjoint(self.spec['reused'][m]))

    def test_opposite_states_identical_words(self):
        cells = self.spec['cells']
        for a,b in zip(cells[::2],cells[1::2],strict=True):
            self.assertTrue(a['eligible'] and b['eligible'])
            self.assertEqual(a['refs']['gray'],b['refs']['gray'])
            self.assertNotEqual(a['refs']['missing'],b['refs']['missing'])
            self.assertEqual(self.texts[a['refs']['missing']],self.texts[b['refs']['missing']])
            self.assertFalse(a['hand']['held'])
            self.assertEqual(b['hand']['target_mask'],3)

    def test_gray_does_not_read_real_input(self):
        k = self.spec['cells'][0]['refs']['gray']
        packed = f.packet(self.spec,self.texts,k,{})
        stage,key,text,pixels = x.e.model.unpack(packed[:-1])
        self.assertEqual((stage,key),(2,k))
        self.assertTrue((pixels==127).all())
        self.assertIn('Current gripper opening: unavailable',text)

    def test_missing_field(self):
        with self.assertRaises(ValueError):
            f.hide('Current gripper opening: unavailable')

    def test_no_profile_substitution(self):
        with self.assertRaisesRegex(ValueError,'profile'):
            x.gate('8b',dict(profile=x.e.model.profile(),checks=[]))


if __name__=='__main__':
    unittest.main()
