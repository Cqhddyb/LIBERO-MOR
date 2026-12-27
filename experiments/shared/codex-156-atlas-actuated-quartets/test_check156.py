from copy import deepcopy
import unittest

import numpy as np
import check156 as c
import run156 as run


class Gate(unittest.TestCase):
    def sample(self):
        events = dict(truth='0'*29+'1'*270+'3'*261, contact='0'*26+'1'+'0'*270+'8'+'0'*262,
                      unrequested={'middle':0., 'bottom':0.}, max_mm=.1, max_deg=.2)
        return dict(commands='1'*64, states='2'*64, joints='3'*64, clear=events['contact'].translate(
            str.maketrans('018','100')), q_end=[-.15,.001,.002,1.], events=events)

    def score(self, data):
        return c.phases(('open_top','on'), ('open_top','on'), data)

    def test_roster_control_and_incidents(self):
        self.assertEqual(c.sha(c.encode(c.locked())), '37e359f6a1dec81d5e642e1e44c7d080a14e99a85dff5a060b5b879fda9d395b')
        self.assertEqual([i for i, x in enumerate(c.history()) if x['status'] == 'physics_warning'], [34,35,41])
        for i in range(48):
            s, _, ops, _ = c.trial(i)
            for op in ops:
                row = c.r.reference()[next(k for k, e in enumerate(c.dev.roster()) if e[2] == op)]
                self.assertEqual(len(run.plan(op, s, row, np.array(row['marks']['tcp']))), 280)

    def test_natural_order(self):
        summary = self.score(self.sample())
        self.assertTrue(summary['witness'])
        self.assertEqual(summary['milestone'], {'open_top':32, 'on':302})

    def test_boundary_is_required(self):
        data = self.sample()
        data['clear'] = data['clear'][:279]+'0'+data['clear'][280:]
        self.assertTrue(self.score(data)['basic'])
        self.assertFalse(self.score(data)['witness'])

    def test_do_not_carry_an_early_contact(self):
        data = self.sample()
        data['events']['contact'] = '0'*26+'1'+'0'*100+'8'+'0'*432
        data['clear'] = data['events']['contact'].translate(str.maketrans('018','100'))
        self.assertTrue(self.score(data)['basic'])
        self.assertFalse(self.score(data)['witness'])

    def test_second_contact_at_onset_is_admissible(self):
        for onset, expected in ((280, False), (281, True)):
            data = self.sample()
            data['events']['truth'] = '0'*29+'1'*(onset-30)+'3'*(561-onset)
            data['events']['contact'] = '0'*26+'1'+'0'*(onset-28)+'8'+'0'*(560-onset)
            data['clear'] = data['events']['contact'].translate(str.maketrans('018','100'))
            self.assertEqual(self.score(data)['second_in_window'], expected)

    def test_previously_achieved_second_goal(self):
        data = self.sample()
        data['events']['truth'] = '0'*29+'1'*75+'3'*4+'1'*191+'3'*261
        self.assertFalse(self.score(data)['second_in_window'])

    def test_prefix_includes_motion_and_events(self):
        body = dict(motion=self.sample(), prefix=dict(states='0'*64, commands='1'*64, joints='2'*64))
        copy = deepcopy(body)
        copy['motion']['events']['contact'] = '0'*560
        self.assertNotEqual(c.shared(copy), c.shared(body))
        copy = deepcopy(body)
        copy['prefix']['commands'] = '4'*64
        self.assertNotEqual(c.shared(copy), c.shared(body))

    def test_missing_or_unplayed(self):
        with self.assertRaises(ValueError):
            c.check(0, dict(key=c.trial(0)[3]['key'], body={}, replay=None))
        with self.assertRaises(ValueError):
            c.report([], pilot=True)
        with self.assertRaises(ValueError):
            c.trial(48)
