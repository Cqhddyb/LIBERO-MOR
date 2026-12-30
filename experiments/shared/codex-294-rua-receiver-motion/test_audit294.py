from copy import deepcopy
import unittest
import audit294 as m


class ReceiverPilot(unittest.TestCase):
    def setUp(self):
        self.rows = m.a.checked('pilot',m.a.PILOT)
        self.records = m.load(m.HERE/'pilot.json.gz',m.PILOT)

    def test_passive_transport(self):
        v = m.report('pilot',m.PILOT,m.a.PILOT)
        self.assertEqual(v['instrumented_replays'],16)
        c = v['by_state']['wrong_bin']
        self.assertEqual((c['n'],c['strict'],c['witnessed']),(7,6,3))
        self.assertEqual((c['strict_and_joint_no_grip'],c['strict_no_grip_conflict'],c['idle_joint']),(3,2,0))
        self.assertEqual(v['wrong_bin_by_origin']['basket']['box_carry'],3)

    def test_missing_partner(self):
        self.assertRaises(ValueError,m.bind,self.rows,self.records[:-1],'pilot')
        self.records[0],self.records[1] = self.records[1],self.records[0]
        self.assertRaises(ValueError,m.bind,self.rows,self.records,'pilot')

    def test_independent_mask(self):
        p,r = m.bind(self.rows,self.records,'pilot')[3]
        self.assertTrue(r['events']['joint_no_grip'])
        v = deepcopy(r)
        v['events']['joint_no_grip'] = False
        self.assertRaises(ValueError,m.independent,p,v)
        v = deepcopy(r)
        v['motion']['a']['bits'] = '0'*280
        self.assertRaises(ValueError,m.independent,p,v)


if __name__=='__main__':
    unittest.main()
