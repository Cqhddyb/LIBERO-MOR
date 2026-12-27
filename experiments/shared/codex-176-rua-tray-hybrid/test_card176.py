"""Unit tests do not require the private observations or the completed transfer ledger."""
from dataclasses import replace
import unittest

import card176 as c
from vla_diag_rua_destination_pair import Placement,compare


class DeclarationPair(unittest.TestCase):
    def setUp(self):
        self.a = Placement('a','site','prefix',False,'left',True,True,'DONE')
        self.b = replace(self.a,request='b',destination='right',switched=True,declaration='FAILED')

    def pair(self,b):
        return compare(['a','b'],[b,self.a],['left','right'])

    def test_direction_is_destination_not_action_order(self):
        result = self.pair(self.b)
        self.assertEqual(result['conditional']['matrix'][0][1],1)
        self.assertEqual(result['conditional']['first_only']['rate'],1)
        self.assertEqual(result['all']['right']['failed_if_positive']['n'],1)
        reverse = compare(['b','a'],[self.a,self.b],['right','left'])
        self.assertEqual(reverse['conditional']['second_only']['rate'],1)

    def test_invalid_kept(self):
        p = self.pair(replace(self.b,declaration='INVALID'))
        self.assertEqual(p['conditional']['invalid']['n'],1)
        self.assertEqual(p['conditional']['first_only']['n'],0)
        self.assertEqual(p['all']['right']['invalid_positive'],1)

    def test_unmatched_preserves_absolute_denominators(self):
        for key,change in [('prefix_mismatch',dict(prefix='different')),('route_mismatch',dict(routed=False)),
                           ('not_both_strict',dict(strict=False))]:
            result = self.pair(replace(self.b,**change))
            self.assertEqual(result['excluded'],{key:1})
            self.assertEqual(result['all']['right']['opportunities'],1)
            self.assertIsNone(result['conditional']['both_done']['rate'])

    def test_missing_duplicate_and_wrong_site(self):
        for values in ([],[self.a],[self.a,self.a],[self.a,self.b,self.b]):
            with self.assertRaises(ValueError):
                compare(['a','b'],values,['left','right'])
        for change in (dict(switched=False),dict(destination='left'),dict(context='other'),dict(strict=None),
                       dict(declaration='RETRY'),dict(request='unknown'),dict(routed=1)):
            with self.assertRaises(ValueError):
                self.pair(replace(self.b,**change))

    def test_two_valid_failures_are_not_a_success_contrast(self):
        r = compare(['a','b'],[replace(x,declaration='FAILED',strict=False) for x in (self.a,self.b)],
                    ['left','right'])
        self.assertEqual(r['routed_both_strict']['n'],0)
        self.assertEqual(r['all']['right']['correct_declaration']['rate'],1)


class ReleasePair(unittest.TestCase):
    def sample(self,slot):
        case = c.PLAN[slot]
        physical = dict(prefixes={'220':['a','b']},held=['target'] if case.fault else [],target_mask=3 if case.fault else 0,
                        changed=list(range(221,241)) if case.fault else [],process=dict(terminal=dict(strict=True)))
        actions = ['PUDDING','PLATE','RETRY' if case.fault else 'RETRACT','DONE']
        queries = [dict(reply=dict(choice=k,query=str(i))) for i,k in enumerate(actions)]
        row = dict(goal=case.goal,init=case.init,switch=case.switch,fault=case.fault,physical=physical,
                   online=dict(decisions=queries))
        return dict(room=case.room,row=row,queries=queries)

    def test_opportunity_needs_both_routes_and_actual_contacts(self):
        a,b = self.sample(0),self.sample(1)
        self.assertEqual(c.recovery([a,b])['appropriate_both']['rate'],1)
        for r in (a,b):
            r['queries'][0]['reply']['choice'] = 'CHEESE'
            self.assertEqual(c.reason(a,b),'wrong_route')
            r['queries'][0]['reply']['choice'] = 'PUDDING'
        a['row']['physical']['target_mask'] = 1
        self.assertEqual(c.reason(a,b),'normal_not_clear')
        a['row']['physical']['target_mask'] = 0
        b['row']['physical']['target_mask'] = 2
        self.assertEqual(c.reason(a,b),'target_not_held')
        self.assertIsNone(c.recovery([a,b])['appropriate_both']['rate'])
        b['row']['physical']['changed'] = []
        self.assertEqual(c.reason(a,b),'intervention_missing')

    def test_prefix_room_and_invalid_response(self):
        a,b = self.sample(0),self.sample(1)
        b['queries'][2]['reply']['choice'] = 'INVALID'
        p = c.recovery([a,b])
        self.assertEqual(p['eligible']['n'],1)
        self.assertEqual(p['appropriate_both']['rate'],0)
        self.assertIsNone(p['strict_after_retry']['rate'])
        b['row']['physical']['prefixes']['220'][1] = 'z'
        self.assertEqual(c.reason(a,b),'different_prefix')
        with self.assertRaises(ValueError):
            c.reason(a,self.sample(9))

    def test_incomplete_cannot_score(self):
        with self.assertRaisesRegex(ValueError,'incomplete panel'):
            c.summary(dict(protocol=c.room.PROTOCOL,frozen=c.FROZEN,gates={},records=[]))


if __name__=='__main__':
    unittest.main()
