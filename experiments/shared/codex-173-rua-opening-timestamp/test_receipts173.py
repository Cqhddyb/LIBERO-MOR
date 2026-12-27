from copy import deepcopy
import unittest

import card173 as c


class Receipts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = c.checked()

    def test_no_double_count(self):
        pilot,rest = c.load()
        old = set(c.panel.frozen()[0]['reused'])
        for m,row in self.report['results'].items():
            self.assertEqual([row[k] for k in ('references','distinct','new_calls','reused','new_physical_episodes')],
                             [240,200,140,60,0])
            new = {q['question'] for q in pilot[m]['calls']+rest[m]['calls']}
            self.assertFalse(old & new)
            self.assertEqual(old | new,set(c.session.keys('all')))
            bad = deepcopy(rest[m])
            bad['calls'][0] = pilot[m]['calls'][0]
            with self.assertRaises(ValueError): c.session.verify(m,'rest',bad)

    def test_balanced_opportunities(self):
        for row in self.report['results'].values():
            for split,n in (('dev',4),('transfer',16)):
                panel = row[split]
                for arm in panel['arms'].values():
                    self.assertEqual(sum(arm['responses'].values()),n)
                    for side in ('normal','blocked'):
                        x = arm[side]
                        self.assertEqual(sum(x['actions'].values()),n)
                        self.assertEqual(x['strict']['d']+x['unobserved'],n)
                        self.assertEqual(x['strict']['d'],x['tolerant']['d'])
                for a,b in c.panel.CONTRASTS:
                    change = panel['comparisons'][a+'_to_'+b]
                    before,after = (panel['arms'][k]['appropriate_both']['n'] for k in (a,b))
                    self.assertEqual(after-before,change['gained']-change['lost'])
                    self.assertEqual(change['blocked']['equal_numeric']['d'],0 if b=='unknown_220' else n)
                    self.assertEqual(change['normal']['equal_numeric']['rate'],None)

    def test_disclosure_and_success_are_distinct(self):
        small,large = [self.report['results'][m]['transfer'] for m in ('2b','8b')]
        pre,post = [small['arms'][k] for k in ('unknown_220','tagged_220')]
        self.assertEqual([r['appropriate_both']['n'] for r in (pre,post)],[0,2])
        self.assertEqual([r['normal']['actions']['RETRY'] for r in (pre,post)],[6,1])
        self.assertEqual(pre['blocked'],post['blocked'])
        self.assertEqual(pre['normal']['strict'],post['normal']['strict'])
        self.assertEqual(large['arms']['current']['appropriate_both']['n'],9)
        for name in c.panel.ARMS[2:]:
            for side in ('normal','blocked'):
                self.assertEqual(large['arms'][name][side]['actions'],{'RETRACT':16})
