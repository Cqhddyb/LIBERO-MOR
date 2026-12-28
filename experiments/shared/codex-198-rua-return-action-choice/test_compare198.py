import unittest

import compare198 as c


class ActionEffects(unittest.TestCase):
    def test_measured_forks_not_repeated_trials(self):
        doc = c.check()
        self.assertEqual(c.sha(c.encode(doc)),'67dd88e36dc3c79221230a7eab083de6ee8d71ca9298bca8b069a7c529584095')
        self.assertIsNone(doc['physical_full_score'])
        flip = doc['menu_contrast']
        self.assertEqual((flip['changed_action'],flip['extra_skill_calls']),(10,280))
        self.assertEqual(flip['strict'],dict(both=23,hold_first_only=1,retry_first_only=1,neither=21))
        self.assertEqual((doc['observed_returns'],doc['sensitivity_returns'],doc['new_physical_trials']),(48,46,0))
        for name,tries,gains,costs in [('hold_first',29,4,2),('retry_first',39,5,3)]:
            v = doc['menus'][name]['sensitivity']['all']
            self.assertEqual(v['strict'],v['supported'])
            r = v['strict']
            self.assertEqual((r['decisive'],r['correct'],r['both_work'],r['neither_works']),(8,5,19,19))
            x = r['explicit']
            self.assertEqual((x['successes'],x['retries'],x['skill_calls'],x['gains'],x['costs']),
                             (24,tries,28*tries,gains,costs))

    def test_invalid_menu_and_swapped_effect(self):
        out = {'x':dict(hold=dict(strict=True,supported=True),retry=dict(strict=False,supported=False))}
        self.assertIsNone(c.compare(out,{'x':'invalid'},{'x':'hold'}))
        self.assertRaises(ValueError,c.compare,out,{'y':'retry'},{'x':'hold'})
        row = c.compare(out,{'x':'hold'},{'x':'retry'})['strict']
        self.assertEqual((row['explicit_only'],row['acceptance_only'],row['correct']),(1,0,1))

    def test_same_total_does_not_imply_same_states(self):
        menus = c.check()['menus']
        x = menus['hold_first']['sensitivity']['all']['strict']
        self.assertEqual(x['explicit']['successes'],x['acceptance']['successes'])
        self.assertEqual((x['explicit_only'],x['acceptance_only']),(1,1))
        self.assertEqual(menus['hold_first']['sensitivity']['matched_origin']['strict']['explicit']['successes'],18)
        self.assertEqual(menus['retry_first']['sensitivity']['matched_origin']['strict']['explicit']['successes'],19)
