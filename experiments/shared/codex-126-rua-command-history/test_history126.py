from collections import Counter
import unittest

from exam126 import locked
from panel126 import encode, sha, text
from score126 import controls, score, submission
from vla_diag_rua_history import HIDDEN, RECEIVERS, route


class History(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.spec = locked()
        cls.refs = controls(cls.spec)

    def test_foreign_log_and_frame(self):
        a,b = self.spec['logs'][:2]
        context = {**a,'expected':a['target']}
        del context['target']
        self.assertEqual(route(a,**context),a['target'])
        for bad in (b,{**a,'episode':b['episode']},{**a,'end':239},{**a,'query':b['query']},
                    {**a,'target':b['target']},{**a,'success':True},{**a,'start':140.0}):
            with self.assertRaises(ValueError):
                route(bad,**context)

    def test_only_history_word_changed(self):
        groups = Counter()
        for j in self.spec['jobs']:
            message = text(j['shown'],j['want'],j['first'])
            self.assertEqual(sha(message.encode()),j['prompt'])
            self.assertNotIn(j['track']+':',message)
            groups[j['query'],message.replace('destination: '+j['shown']+'.','destination: __.')] += 1
        self.assertEqual(sorted(groups.values()),[3]*24)

    def test_shortcut_and_fixed_messages(self):
        shortcut = self.refs['log_only']
        self.assertEqual([p['single']['n'] for p in shortcut['tracks'].values()],[24,0,12])
        self.assertEqual(shortcut['history_pairs']['current_only'],24)
        self.assertEqual(shortcut['both_histories']['n'],0)
        self.assertEqual(set(shortcut['fixed_text_image']),set((*RECEIVERS,HIDDEN)))
        for v in shortcut['fixed_text_image'].values():
            self.assertEqual(v['unchanged'],12)
        for k in ('first','keep'):
            self.assertEqual(self.refs[k]['history_pairs']['both'],12)
            self.assertEqual(self.refs[k]['history_pairs']['neither'],12)

    def test_oracle(self):
        upper = self.refs['verified_upper_bound']
        self.assertEqual(upper['history_pairs']['both'],24)
        self.assertTrue(all(v['both_correct']==12 for v in upper['fixed_text_image'].values()))
        self.assertTrue(all('same_text_switch_image' not in panel for panel in upper['tracks'].values()))

    def test_incomplete_and_invalid(self):
        rows = [dict(question=j['request'],answer='not a button') for j in self.spec['jobs']]
        for bad in (rows[:-1],rows+[rows[0]],[*rows[:-1],dict(question='foreign',answer='A')]):
            with self.assertRaises(ValueError):
                submission(self.spec,bad)
        result = submission(self.spec,rows)
        self.assertEqual(result['history_pairs']['invalid'],24)
        self.assertIsNone(result['tracks']['crossed']['valid_only']['rate'])

    def test_no_condition_swaps(self):
        jobs = self.spec['jobs']
        wrong = [{**j,'shown':HIDDEN} if j['track']=='crossed' else j for j in jobs]
        for modified in (wrong,[*jobs[:-1],jobs[0]]):
            with self.assertRaises(ValueError):
                score({**self.spec,'jobs':modified}, ['A']*72)


if __name__=='__main__':
    unittest.main()
