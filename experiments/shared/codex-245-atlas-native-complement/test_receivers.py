"""Receiver identity, release, contact union and opportunity counterexamples."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[3]/'scripts'))
import vla_diag_atlas_receiver_events as judge


def case(layer='sorting',index=0):
    ref = judge.catalog.sources()[layer][index]
    rec,_ = judge.catalog.compile_entry(layer,ref)
    names,goal,other = judge.bind(rec)
    empty = dict(max_mm=0.0,max_deg=0.0,contact_ticks=0,within_limits=True)
    return rec,dict(atoms={k:('3' if k in goal else '0')*560 for k in judge.ATOMS},
                    fingers={k:'0'*560 for k in names},
                    collateral=dict(by_body={k:empty.copy() for k in other},contact_ticks=0,minimal_effect=True))


class Counterexamples(unittest.TestCase):
    def test_actual_predicates_and_key(self):
        rec,s = case()
        names,goal,other = judge.bind(rec)
        self.assertEqual(goal,('ap','br'))
        self.assertEqual(names[2:4],('wooden_tray_1','basket_1'))
        self.assertEqual(other,{names[-1]})
        changed = deepcopy(rec)
        changed['task']['predicates'][0][0] = 'on'
        self.assertRaises(ValueError,judge.score,changed,s)
        self.assertRaises(ValueError,judge.score,case('low')[0],s)
        self.assertRaises(ValueError,judge.evaluate,'other',dict(request=rec['task']['request_id'],streams=s))
        self.assertRaises(ValueError,judge._unique,[('atoms',1),('atoms',2)])

    def test_opposite_goal_same_motion(self):
        for layer in ('sorting','low'):
            rec,s = case(layer)
            other = case(layer,1)[0]
            self.assertEqual(other['task']['start_id'],rec['task']['start_id'])
            yes,no = judge.score(rec,s),judge.score(other,s)
            self.assertTrue(yes['strict'] and yes['strict20'] and yes['tolerant'])
            self.assertEqual(yes['local'],dict(first=[10,10],last=[True,True]))
            self.assertFalse(no['strict'] or no['tolerant'])
            self.assertTrue(no['reversed_predicate'])
            self.assertIsNone(no['lost'])

    def test_script_order_is_not_required(self):
        rec,s = case()
        s['atoms']['ap'] = '0'*550+'3'*10
        out = judge.score(rec,s)
        self.assertEqual(out['local']['first'],[560,10])
        self.assertTrue(out['strict'])
        self.assertFalse(out['followed'])
        self.assertIsNone(out['strict20'])

    def test_followup_and_loss(self):
        rec,s = case('low')
        s['atoms']['br'] = '0'*530+'3'*30
        self.assertTrue(judge.score(rec,s)['strict20'])
        s['atoms']['br'] = '0'*531+'3'*29
        self.assertIsNone(judge.score(rec,s)['strict20'])
        s['atoms']['br'] = '3'*29+'0'*531
        early = judge.score(rec,s)
        self.assertFalse(early['strict20'])
        self.assertTrue(early['lost'])
        s['atoms']['br'] = '3'*30+'0'*530
        self.assertTrue(judge.score(rec,s)['strict20'])
        self.assertTrue(judge.score(rec,s)['lost'])

    def test_support_is_not_the_native_predicate(self):
        rec,s = case()
        s['atoms']['br'] = '1'*560
        out = judge.score(rec,s)
        self.assertTrue(out['strict'] and out['tolerant'])
        self.assertFalse(out['supported'])
        self.assertEqual(out['local']['last'],[True,False])
        s['atoms']['br'] = '2'*560
        self.assertFalse(judge.score(rec,s)['strict'])

    def test_touch_and_movement_are_separate(self):
        rec,s = case('low')
        spare = next(iter(s['collateral']['by_body']))
        s['fingers'][spare] = '0'*558+'11'
        self.assertRaises(ValueError,judge.score,rec,s)
        body = s['collateral']['by_body'][spare]
        body['contact_ticks'] = s['collateral']['contact_ticks'] = 2
        body['max_mm'] = body['max_deg'] = 10
        out = judge.score(rec,s)
        self.assertFalse(out['strict'] or out['other_run3'])
        self.assertTrue(out['tolerant'])
        body['max_deg'] = 11
        self.assertRaises(ValueError,judge.score,rec,s)
        body['within_limits'] = s['collateral']['minimal_effect'] = False
        self.assertFalse(judge.score(rec,s)['tolerant'])
        body['max_deg'] = float('nan')
        self.assertRaises(ValueError,judge.score,rec,s)

    def test_bystander_union_cannot_double_count(self):
        rec,s = case('shared')
        impact = s['collateral']
        self.assertIn('plate_1',impact['by_body'])
        for k,v in impact['by_body'].items():
            v['contact_ticks'] = 1
            s['fingers'][k] = '1'+'0'*559
        impact['contact_ticks'] = 2
        self.assertRaises(ValueError,judge.score,rec,s)
        impact['contact_ticks'] = 1
        self.assertTrue(judge.score(rec,s)['strict'])
        s['fingers']['plate_1'] = '011'+'0'*557
        impact['by_body']['plate_1']['contact_ticks'] = 2
        impact.update(contact_ticks=3,minimal_effect=False)
        out = judge.score(rec,s)
        self.assertTrue(out['other_run3'] and out['strict'])
        self.assertFalse(out['tolerant'])

    def test_missing_wrong_and_incomplete_channels(self):
        rec,s = case()
        for bad in ('','0'*559,'0'*561,'4'*560):
            s['atoms']['br'] = bad
            self.assertRaises(ValueError,judge.score,rec,s)
        s['atoms']['br'] = '3'*560
        del s['fingers']['basket_1']
        self.assertRaises(ValueError,judge.score,rec,s)
        rec,s = case('low')
        s['collateral']['by_body'] = {}
        self.assertRaises(ValueError,judge.score,rec,s)

    def test_target_contact_blocks_release_and_checks_both_destinations(self):
        rec,s = case('low')
        s['fingers'][rec['objects'][0]+'_1'] = '0'*559+'2'
        out = judge.score(rec,s)
        self.assertFalse(out['tolerant'] or out['strict'])
        packed = s['atoms'].copy()
        packed['ap'] = '3'*559+'7'
        self.assertRaises(ValueError,judge.packed_local,rec,packed)
        packed['ar'] = '0'*559+'4'
        self.assertEqual(judge.packed_local(rec,packed),out['local'])
        self.assertEqual(out['local']['last'],[False,True])


if __name__=='__main__':
    unittest.main()
