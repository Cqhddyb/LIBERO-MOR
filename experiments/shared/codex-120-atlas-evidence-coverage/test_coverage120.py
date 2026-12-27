import unittest

import coverage120 as c


class Evidence(unittest.TestCase):
    def test_repeated_assignment_and_layout(self):
        s = next(iter(c.bank.SCENES))
        key = (s,0,'ap')
        with self.assertRaises(ValueError):
            c.counts([key,key])
        v = c.counts([key,(s,1,'ap')])
        self.assertEqual([v[k] for k in ('requests','starts','graphs','semantics','scene_tasks')],[2,2,1,1,1])

    def test_room_is_not_a_new_instruction(self):
        main = next(iter(c.bank.SCENES))
        room = main.replace('main--','kitchen--')
        self.assertEqual(c.counts([(main,0,'ap'),(room,1,'ap')])['semantics'],1)
        self.assertEqual(c.counts([(main,0,'ar'),(room,1,'ar')])['semantics'],2)

    def test_reject_missing_and_unknown(self):
        with self.assertRaises(ValueError):
            c.graph_rows(set(),{('ghost',0,'ap-br')},{},set())
        with self.assertRaises(ValueError):
            c.graph_rows(set(),set(),{s:[0] for s in c.bank.SCENES},set())

    def test_independent_recount(self):
        v = c.check()
        p = v['clean_native']
        self.assertEqual(p['tbd_original']['requests']+p['tbd_four_workspaces']['requests']-p['tbd_reused'],96)
        self.assertEqual(p['replay_receipts'],116)
        self.assertEqual(p['either_model']['dual_semantics'],0)
        self.assertEqual(v['dual_control']['paired_on_new_graphs']['graphs'],150)
        self.assertEqual(v['dual_control']['both']['graphs'],168)
