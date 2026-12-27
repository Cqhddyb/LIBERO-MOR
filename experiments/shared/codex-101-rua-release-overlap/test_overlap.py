"""Check the exclusion rules independently of the observed overlap size."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / 'scripts'))
import vla_diag_rua_audit as a


class TestOverlap(unittest.TestCase):
    def setUp(self):
        reply = dict(query='packet', choice='RETRY')
        decision = dict(reply=reply, rgb=['front','wrist'], opening=0.1, reused=False)
        self.old = dict(key='parent', init=1, goal='ap', switch=False, fault=True,
                        physical=dict(prefixes={'240':['actions','states']}, process=dict(terminal=dict(strict=True))),
                        online=dict(decisions=[None,None,decision]))
        self.new = dict(row=deepcopy(self.old), queries=[None,None,dict(prompt='prompt', reply=deepcopy(reply))])
        self.new['row']['key'] = a.sha(a.encode([a.online.PROTOCOL, a.online.PIN, 'parent']))
        self.meta = dict(arm='intact', parent='parent', rgb=['front','wrist'], prompt='prompt', query='packet')
        self.reply = reply

    def evaluate(self, both=True):
        return a.compare_side(self.old, self.new, self.meta, self.reply, both, {'RETRY':{'strict':True}})

    def test_public_cards_and_join(self):
        report, fixed, actual = a.recount()
        self.assertEqual(a.encode(report)+b'\n', a.text(a.HERE/'overlap.json'))
        p = report['panels']['combined']
        self.assertEqual(sum(p['eligibility'].values()), 20)
        self.assertEqual(p['reached_retried_strict']['d'], fixed['panels']['combined']['intact']['fault']['RETRY'])
        self.assertEqual(p['eligibility']['both']+p['eligibility']['online_only'],
                         actual['panels']['combined']['online_8b']['correctly_routed_release_pairs']['eligible']['n'])
        self.assertEqual(report['added_rollouts']+report['added_calls'], 0)

    def test_exact_and_noneligible(self):
        self.assertTrue(self.evaluate()['branch_agrees'])
        self.assertIsNone(self.evaluate(False)['choice_agrees'])
        self.new['row']['physical']['process']['terminal']['strict'] = False
        self.assertFalse(self.evaluate()['branch_agrees'])

    def test_observation_is_not_a_physical_prefix(self):
        self.new['row']['physical']['prefixes']['240'][1] = 'other'
        self.assertFalse(self.evaluate()['exact'])
        self.assertIsNone(self.evaluate()['branch_agrees'])

    def test_prompt_rounding_cannot_hide_changed_packet(self):
        self.new['row']['online']['decisions'][2]['reply']['query'] = 'other'
        self.new['queries'][2]['reply']['query'] = 'other'
        self.assertIsNone(self.evaluate()['choice_agrees'])

    def test_decision_changed_omit_branch(self):
        self.new['row']['online']['decisions'][2]['reply']['choice'] = 'RETRACT'
        self.new['queries'][2]['reply']['choice'] = 'RETRACT'
        self.assertFalse(self.evaluate()['choice_agrees'])
        self.assertIsNone(self.evaluate()['branch_agrees'])

    def test_no_unpaired_or_perturbed_inputs(self):
        self.meta['arm']='mask_rgb'
        with self.assertRaises(ValueError):
            self.evaluate()
        self.meta['arm']='intact'
        self.new['row']['switch']=True
        with self.assertRaises(ValueError):
            self.evaluate()

    def test_empty_is_not_zero_and_single_side_is_not_a_pair(self):
        empty = a.summarize([dict(status='online_only')])
        self.assertIsNone(empty['branch_strict_agrees']['rate'])
        self.assertIsNone(empty['reached_retried_strict']['rate'])
        result = a.summarize([dict(status='both', online_reason='eligible', fault_strict=True,
                                   normal=self.evaluate(False),fault=self.evaluate())])
        self.assertEqual(result['sides']['fault']['choice_agrees']['d'],1)
        self.assertEqual(result['both_choices_agree']['d'],0)
        self.assertEqual(result['reached_retried_strict']['n'],1)


if __name__ == '__main__':
    unittest.main()
