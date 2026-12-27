"""The first tool did not transfer; a missing skill is not a failed control."""
import copy
import unittest
import gate129 as g


class TestGate(unittest.TestCase):
    def setUp(self):
        self.doc = g.checked(g.HERE/'gate.json', 'acdc19e1afccdceba96b1998231b729af15cf589341e6071402bbf9991e0191c')

    def test_unavailable(self):
        self.assertEqual([e['missing'] for e in self.doc['estimates']], ['brown_box']*4+['blue_box'])
        self.assertEqual(self.doc['summary'], dict(matched=5, available=[], registered=20,
                         dispatchable=0, tool_calls=5, agent_calls=0, control_ticks=0))

    def test_no_overlap(self):
        self.assertFalse(set(self.doc['keys']) & {g.jaw.key(g.pc.request(i,x)) for i,x in g.pc.PLAN})
        with self.assertRaises(ValueError):
            g.skill_key(g.pc.request(1, 'ap'))

    def test_swap_layout(self):
        rows = self.doc['cpu']
        rows[0],rows[1] = rows[1],rows[0]
        with self.assertRaises(ValueError):
            g.cpu_proof(rows)

    def test_reject_unpaired_or_unbound(self):
        for field, value in [('missing',None), ('missing','plate'), ('other_pin','a'*64), ('tool_ns',0)]:
            est = copy.deepcopy(self.doc['estimates'])
            est[0][field] = value
            with self.assertRaises(ValueError):
                g.report(self.doc['cpu'], est)

    def test_bound_sensor_and_geometry(self):
        cpu, est = self.doc['cpu'], self.doc['estimates']
        est[1]['views']['agentview']['fields']['color'] = 'a'*64
        with self.assertRaises(ValueError):
            g.report(cpu, est)
        cpu[0][1]['hits'][0] = 0
        with self.assertRaises(ValueError):
            g.cpu_proof(cpu)


if __name__ == '__main__':
    unittest.main()
