from copy import deepcopy
import unittest

import audit


class PairedAudit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = audit.read(audit.HERE/'development.json.gz')

    def test_public_card(self):
        card = audit.check(True)
        self.assertEqual(card['reused_controls'], 4)
        self.assertEqual(card['new_lockstep_cost']['requests'], 192)
        self.assertTrue(all(p['eligible']==4 for p in card['panels']['development'].values()))

    def test_no_opportunity_is_not_failure(self):
        p = audit.panel(self.rows[1:4:2])
        self.assertIsNone(p['perturbed']['strict20_if_followed']['rate'])
        self.assertEqual(audit.table([],[])['clean'], audit.ratio(0,0))

    def test_followup_is_not_terminal_success(self):
        p = audit.outcome(self.rows[5])
        self.assertTrue(p['strict20_if_followed'])
        self.assertTrue(p['endpoint_loss_if_reached'])
        self.assertFalse(p['strict'])

    def test_exclusions_remove_both_sides_not_cost(self):
        rows = deepcopy(self.rows[::2])
        rows[-1]['effect'].update(status='invalid', reasons=['insufficient_effect'])
        p = audit.panel(rows)
        self.assertEqual((p['invalid'],p['all_dispatch_cost']['episodes']),(1,4))
        self.assertEqual(p['matched']['tolerant']['clean'],audit.ratio(0,3))
        self.assertEqual(p['matched']['tolerant']['perturbed'],audit.ratio(0,3))
        self.assertIsNone(p['by_goal']['br']['strict']['clean']['rate'])

    def test_pair_integrity(self):
        for change in ('repeat','order','replay','time','status'):
            rows = deepcopy(self.rows)
            if change=='repeat': rows[-1]=rows[0]
            if change=='order': rows.reverse()
            if change=='replay': rows[0]['replay']['physical']='0'*64
            if change=='time': rows[0]['timebase']['wall_ns'][-1]+=10000
            if change=='status': rows[0]['effect']['status']='invalid'
            with self.subTest(change=change),self.assertRaises(ValueError):
                audit.validate('development', rows)

    def test_equal_totals_can_hide_both_directions(self):
        x=audit.table([True,False,True,False],[True,True,False,False])
        self.assertEqual([x[k] for k in ('both','lost','gained','neither')],[1,1,1,1])
