from copy import deepcopy
import unittest
import audit233 as audit
from audit233 import cli


class Joint(unittest.TestCase):
    def test_weight_by_predicate_conjunction(self):
        x = cli.breadth([('g','a',True),('g','b',False),('h','a',True)])
        self.assertEqual((x['yes'],x['n'],x['at_least_once']),(2,3,2))
        self.assertEqual(x['semantic_mean'],dict(numerator=3,denominator=4))
        self.assertEqual(x['repeated'], dict(n=1,some=1,all=0,never=0))

    def test_no_missing_or_duplicate(self):
        for rows in [[], [('g','a',None)], [('g','a',True),('g','a',False)]]:
            with self.assertRaises(ValueError):
                cli.breadth(rows)

    def test_loss_only_with_an_opportunity(self):
        r = dict(strict=False,tolerant=False,first_pass=False,first=[31,None],last=[False,False])
        self.assertTrue(cli.verified_events(r)['lost_all'])
        r['first'] = [None,None]
        self.assertFalse(cli.verified_events(r)['lost_all'])
        r['last'][0] = True
        with self.assertRaises(ValueError):
            cli.verified_events(r)

    def test_partial_panel_never_scored(self):
        doc = dict(results={p:dict(status='partial_panel_receipt') for p in cli.POLICIES})
        with self.assertRaises(ValueError):
            cli.comparison([doc])

    def test_identity_and_state(self):
        task = dict(request_id='trial', bddl_sha256='1'*64, start_id='start', seed=41, arena='a',
                    semantic_id='g', scene_id='scene', instruction='move two boxes')
        entry = dict(layer='shared', task=task, evidence=dict(trace='2'*64,end='3'*64))
        profile = dict(profile='4'*64,identity=dict(policy='A',adapter='A',reset_seed=1))
        r = dict(start='start', bddl='1'*64, request='trial',seed=41, semantic='g',trace='2'*64,end='3'*64,
                 rgb=dict(agentview='5'*64,robot0_eye_in_hand='6'*64),profile='4'*64,
                 key=cli.trial_key(task,profile['identity']),receipt=None)
        checked = cli.bind(entry,'shared',r,profile)
        self.assertEqual(checked['status'],'reserved_222')
        self.assertIsNone(checked['events'])
        for key in ('key','bddl','seed','request','profile','trace','end'):
            with self.assertRaises(ValueError):
                cli.bind(entry,'shared',dict(r,**{key:'0'*64}),profile)
        changed = deepcopy(entry)
        changed['task']['instruction'] += ' again'
        with self.assertRaises(ValueError):
            cli.bind(changed,'shared',r,profile)

    def test_constant_profiles(self):
        self.assertEqual(cli.breadth([('u','a',False),('u','b',False)])['repeated']['never'],1)
        self.assertEqual(cli.breadth([('u','a',True),('u','b',True)])['repeated']['all'],1)

    def test_only_native_comparison_can_report_old_reset_drift(self):
        task = dict(request_id='trial', bddl_sha256='1'*64, start_id='start', seed=41, arena='a',
                    semantic_id='g', scene_id='scene', instruction='move two boxes')
        entry = dict(layer='original', task=task, evidence=dict(trace='2'*64,end='3'*64))
        profile = dict(profile='4'*64,identity=dict(policy='A',adapter='A',reset_seed=1))
        r = dict(start='start', bddl='1'*64, request='trial',seed=41, semantic='g',trace='2'*64,end='7'*64,
                 rgb=dict(agentview='5'*64,robot0_eye_in_hand='6'*64),profile='4'*64,
                 key=cli.trial_key(task,profile['identity']),strict=False,tolerant=True,first_pass=False,
                 first=[None,None],last=[False,False],raw='8'*64,replay='9'*64)
        self.assertEqual(cli.parity(entry,r),dict(trace=True,end=False))
        with self.assertRaisesRegex(ValueError,'different reset'):
            cli.bind(entry,'first',r,profile)
        self.assertEqual(cli.bind(entry,'first',r,profile,native_only=True)['status'],'complete_panel')
        with self.assertRaisesRegex(ValueError,'different reset'):
            cli.bind(dict(entry,layer='low'),'low',r,profile,native_only=True)
        with self.assertRaisesRegex(ValueError,'different task'):
            cli.bind(entry,'first',dict(r,seed=42),profile,native_only=True)
