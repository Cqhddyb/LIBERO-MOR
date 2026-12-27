from copy import deepcopy
import unittest

import card171 as c


class ReceiptChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = c.checked()

    def test_no_duplicate_or_refilled_calls(self):
        for model,report in self.report['results'].items():
            self.assertEqual([report[k] for k in ('distinct','references','new_calls','reused')], [100,160,60,40])
            self.assertEqual(report['new_physical_episodes'],0)
            for part,n in [('dev',4),('transfer',16)]:
                row = report[part]
                for key,arm in row['arms'].items():
                    self.assertEqual(arm['identical_pairs'], n if key=='old_both' else 0)
                    for name in ('blocked','normal'):
                        side = arm[name]
                        self.assertEqual(side['strict']['d']+side['unobserved'],n)
                        self.assertEqual(side['tolerant']['d']+side['unobserved'],n)
                    self.assertEqual(sum(arm['responses'].values()),n)
                for left,right in c.panel.CONTRASTS:
                    diff = row['comparisons'][left+'_to_'+right]
                    self.assertLessEqual(diff['answers_changed'],diff['visible_changed'])
                    self.assertEqual(diff['gained']-diff['lost'], row['arms'][right]['appropriate_both']['n']-
                                     row['arms'][left]['appropriate_both']['n'])

    def test_wrong_reply_or_image_commitment(self):
        for model,doc in c.load()[0].items():
            for field, value in [('question', '0'*64),('packet','f'*64),('wait_ns',0),('word','A')]:
                bad = deepcopy(doc)
                bad['rows'][0][field] = value
                with self.assertRaises(ValueError):
                    c.session.verify(model, 'pilot', bad)
            with self.assertRaises(ValueError):
                c.session.verify(model, 'rest', doc)

    def test_reconstructed_current_answers(self):
        current = c.panel.old.check()['models']
        for model,doc in self.report['results'].items():
            for part in ('dev','transfer'):
                prior = current[model]['report'][part]['arms']['intact']
                now = doc[part]['arms']['current']
                self.assertEqual(prior['appropriate_both'],now['appropriate_both'])
                self.assertEqual(prior['normal'],now['normal'])
                self.assertEqual(prior['blocked'],now['blocked'])

    def test_reject_foreign_history_even_at_the_right_time(self):
        a,b = c.panel.room.PLAN[:2]
        _,views = c.panel.sensors(a)
        with self.assertRaises(ValueError):
            c.panel.select(b,views,'current')

    def test_selectivity_can_change_despite_identical_outcomes(self):
        data = self.report['results']['8b']['transfer']
        current,stale = [data['arms'][k] for k in ('current','old_opening')]
        self.assertEqual([v['appropriate_both']['n'] for v in (current,stale)], [9,0])
        for side in ('normal','blocked'):
            for kind in ('strict','tolerant'):
                self.assertEqual(current[side][kind],stale[side][kind])
        delta = data['comparisons']['current_to_old_opening']
        self.assertEqual((delta['visible_changed'],delta['answers_changed'],delta['lost']), (16,10,9))
