"""Offline checks of actual pilot records and spatial control limits."""
from copy import deepcopy
import unittest
import audit282 as a


class TestRecount(unittest.TestCase):
    def test_real_control(self):
        result,refs = a.recount(True)
        self.assertEqual(result['admitted'],[0,1,2,3])
        self.assertTrue(all(x['order']==[1,-1] for x in refs))
        self.assertEqual(result['word_order']['selected_correct'],24)
        self.assertEqual(result['word_order']['all_eight'],0)
        self.assertEqual(len({r['instruction'] for r in refs}),4)
        self.assertIsNone(result['execution_score'])

    def test_offline_spatial_boundaries(self):
        self.assertEqual(a.side([3,2,0,0,0],[60,72]),1)
        self.assertEqual(a.side([3,2,0,0,0],[61,72]),0)
        self.assertEqual(a.side([3,2,0,0,0],[108,40]),-1)
        with self.assertRaises(ValueError):
            a.side([3,2,0,0,0],[108,511])

    def test_substitution(self):
        _,inputs = a.base.inputs()
        j = a.identities(inputs)[0]
        r = a.read(a.HERE/'pilot.json.gz')[0]
        source = a.read(a.HERE/'original.json.gz')[0]
        raw = a.read(a.base.HERE/'pilot.json.gz')[0]
        old = a.read(a.base.PARENT/'cpu.json.gz')['rows'][0]['branches'][0]
        self.assertEqual(a.check_row(j,r,source,raw,old),([],[1,-1]))
        fake = deepcopy(r)
        fake['capture']['x'] = [0,0]
        self.assertIn('small_gap',a.check_row(j,fake,source,raw,old)[0])
        with self.assertRaises(ValueError):
            a.check_row(j,dict(r,physical=old),source,raw,old)
        with self.assertRaises(ValueError):
            a.check_row(j,r,dict(source,mask=a.pin('bad')),raw,old)
        with self.assertRaises(ValueError):
            a.check_row(j,dict(r,capture=None),source,raw,old)
