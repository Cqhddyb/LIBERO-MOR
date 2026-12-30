import unittest
import receiver as r


class NewHost(unittest.TestCase):
    def test_development_records(self):
        self.assertEqual(r.replay()['pilot']['replays'],16)

    def test_example_and_time_offset(self):
        p = r.example()
        self.assertEqual(r.evaluate(p)['first_co_transport'],284)
        p['first_step'],p['last_step'] = 1,6
        self.assertEqual(r.evaluate(p)['first_co_transport'],4)
        p['inside_contact'] = '333133'
        self.assertFalse(r.evaluate(p)['co_transport_without_target_grip'])

    def test_contact_alone(self):
        p = r.example()
        p['container']['xyz'] = [p['container']['xyz'][0]]*7
        v = r.evaluate(p)
        self.assertFalse(v['container_transport'])
        self.assertIsNone(v['first_co_transport'])
        self.assertIsNone(v['event_steps']['target']['grip'])

    def test_direct_and_coincident(self):
        p = r.example()
        p['target']['fingers'] = '333300'
        v = r.evaluate(p)
        self.assertTrue(v['target_transport'] and v['container_transport'])
        self.assertEqual(v['first_co_transport'],284)
        self.assertFalse(v['co_transport_without_target_grip'])
        p['container']['fingers'] = '000000'
        self.assertTrue(r.evaluate(p)['target_transport'])
        self.assertIsNone(r.evaluate(p)['first_co_transport'])

    def test_incomplete(self):
        for key,v in [('hz',10),('last_step',287),('first_step',True),('inside_contact','33333')]:
            p = r.example()
            p[key] = v
            self.assertRaises(ValueError,r.evaluate,p)
        p = r.example()
        p['container']['name'] = p['target']['name']
        self.assertRaises(ValueError,r.evaluate,p)
        p = r.example()
        p['target']['xyz'].pop(0)
        self.assertRaises(ValueError,r.evaluate,p)
        self.assertRaises(ValueError,r.unique,[('sample',1),('sample',2)])


if __name__=='__main__':
    unittest.main()
