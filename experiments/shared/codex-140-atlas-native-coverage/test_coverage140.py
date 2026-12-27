import unittest

import coverage140 as c


class NativeInventory(unittest.TestCase):
    def test_exact_public_inventory(self):
        result = c.check()
        self.assertEqual(result['model_requests'],294)
        self.assertEqual(result['either']['requests'],274)
        self.assertEqual(result['both']['requests'],20)
        self.assertEqual(result['missing']['semantics'],2)
        self.assertEqual(result['either']['graphs'],99)
        self.assertEqual(result['component_controls']['same_initial_rgb']['both'],20)
        self.assertEqual(result['component_controls']['same_response_profile'],
                         dict(none=173,one=0,both=4,unknown=1))

    def test_new_start_does_not_add_a_semantic_task(self):
        scene = next(iter(c.bank.SCENES))
        a,b = (scene,0,'ap'),(scene,1,'ap')
        gap = c.gap({a,b},{a})
        self.assertEqual([gap[k] for k in ('requests','semantics','scene_tasks','starts')],[1,0,0,1])
        self.assertRaises(ValueError,c.gap,{a},{b})
        self.assertRaises(ValueError,c.counts,[a,a])

    def test_components_are_not_substitutes(self):
        source = dict(reset=('a','b'),rgb={'front':'f','wrist':'w'},profile='ref')
        group = {('s',0,'ap'):source}
        self.assertEqual(c.match(group,'s',1,'ap',source),[True,False,False,False,False])
        self.assertEqual(c.match(group,'s',0,'bp',source),[False]*5)
        self.assertEqual(c.match(group,'s',0,'ap',source),[True]*5)
        self.assertEqual(c.match(group,'s',0,'ap',{**source,'reset':('z','b')}),[True,True,False,False,False])
        self.assertEqual(c.match(group,'s',0,'ap',{**source,'rgb':{}}),[True,True,True,False,False])

    def test_unknown_profile_not_an_automatic_match(self):
        source = dict(reset='held',rgb='front',profile=None)
        match = c.match({('s',0,'ap'):source},'s',0,'ap',{**source,'profile':'ref'})
        self.assertIsNone(match[-1])
        self.assertEqual(c.inventory([[match,[True]*5]])['same_response_profile']['unknown'],1)
        self.assertRaises(ValueError,c.inventory,[[match]])

    def test_mismatched_camera_handovers(self):
        v = dict(trace='trajectory',end='start',rgb='same')
        proof = dict(cpu=[v],gpu=[v,{**v,'rgb':'other'}])
        self.assertRaises(ValueError,c.start,proof,'ref')


if __name__=='__main__':
    unittest.main()
