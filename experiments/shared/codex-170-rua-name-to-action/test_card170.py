import unittest
import card170


class Archived(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cards = card170.checked()

    def test_three_disjoint_panels(self):
        for doc in self.cards.values():
            self.assertEqual((doc['original_questions'],doc['new_calls'],doc['new_episodes']), (162,0,0))
            keys = [r['key'] for x in doc['splits'].values() for r in x['rgb']['cases']]
            self.assertEqual(len(set(keys)), 26)
            for views in doc['splits'].values():
                for arm in views['gray']['overall'].values():
                    self.assertEqual(arm['full_pairs']['n'], 0)
                for view in views.values():
                    s = view['overall']
                    for k in ('consensus','first','second'):
                        delta = s[k]['vs_worker']
                        self.assertEqual(delta['both']+delta['lost'], s['worker']['correct']['n'])
                        self.assertEqual(delta['both']+delta['gained'], s[k]['correct']['n'])
                        self.assertEqual(delta['both']+delta['lost']+delta['neither']+delta['gained'],
                                         s[k]['correct']['d'])
                        for metric in ('coverage','correct','full_pairs'):
                            self.assertEqual(sum(part[k][metric]['n'] for part in view['layouts'].values()),
                                             s[k][metric]['n'])

    def test_two_orders_without_selection(self):
        for m, totals in [('2b',[33,32,44,52]),('8b',[31,8,40,32])]:
            r = self.cards[m]['splits']['living_transfer']['rgb']['overall']
            self.assertEqual([r[k]['correct']['n'] for k in card170.rule.MODES], totals)
            c = r['consensus']
            self.assertEqual(c['coverage']['n'], c['correct']['n'])
            self.assertEqual(c['vs_worker']['lost'], c['vs_worker']['lost_to_abstention'])

    def test_actions_when_both_names_were_right(self):
        t = self.cards['2b']['splits']
        r = t['living_transfer']['rgb']['by_name']['right']
        self.assertEqual((r['states'], r['release']['correct']['n'], r['keep']['correct']['n']), (8,15,2))
        self.assertEqual(t['main']['rgb']['overall']['consensus']['vs_worker']['gained'], 14)
        for m in self.cards.values():
            for panel in m['splits'].values():
                self.assertEqual(panel['rgb']['by_name']['right']['all_four']['n'], 0)
