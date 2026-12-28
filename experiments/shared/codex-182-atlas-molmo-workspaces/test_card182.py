from copy import deepcopy
import unittest

import card182 as c
from card182 import overlap as o


def entry(left,right,init=0,match=(True,True)):
    def fields(strict):
        return {k:None if k in ('lost_by_end','strict20') else strict for k in o.workspace.METRICS}
    return dict(instruction='same',init=init,eligible=match,flags=(fields(left),fields(right)))


class CommonOpportunities(unittest.TestCase):
    def test_direction_and_partial_groups(self):
        pairs = {('basket',('a',),k):{0:entry(True,False),1:entry(False,True)} for k in c.bank.ASSIGNMENTS[:4]}
        pairs['basket',('b',),'ap'] = {0:entry(False,False),1:entry(False,False)}
        row = o.aggregate(pairs)['basket']['single']
        self.assertEqual((row['object_groups'],row['request_pairs'],row['complete_groups']),(2,5,1))
        self.assertEqual(row['strict_group_direction']['all'],[[0,0,1],[0,1,0],[0,0,0]])
        self.assertEqual(row['strict_group_direction']['complete_only'],[[0,0,1],[0,0,0],[0,0,0]])
        self.assertEqual(row['left']['metrics']['strict']['first_only'],4)
        self.assertEqual(row['right']['metrics']['strict']['second_only'],4)
        self.assertIsNone(row['left']['metrics']['strict20']['second_minus_first'])

    def test_exclusions_and_unmatched_text(self):
        pairs = {('wooden_tray',('a',),'ap'):{0:entry(True,False)},
                 ('wooden_tray',('b',),'bp'):{0:entry(True,False),1:entry(False,True,1)},
                 ('wooden_tray',('c',),'ar'):{0:entry(True,False),1:entry(False,True,0,(True,False))}}
        row = o.aggregate(pairs)['wooden_tray']['single']
        self.assertEqual(row['excluded'],dict(missing_room=1,changed_layout=1,unmatched_or_missing_response_profile=1))
        self.assertEqual(row['request_pairs'],0)
        pairs['wooden_tray',('a',),'ap'][1] = dict(entry(True,True),instruction='different')
        with self.assertRaises(ValueError):
            o.aggregate(pairs)

    def test_partial_panel(self):
        docs = c.read(c.HERE/'pilot.json')
        result,rows,triple,summary = c.collect({-1:docs})
        self.assertEqual((result['measured'],len(result['pending']),summary),(6,450,None))
        self.assertEqual(c.summarize(list(rows.values())[:4],280)['policy_calls'],112)
        self.assertEqual(c.summarize(list(rows.values())[4:],560)['policy_calls'],112)
        with self.assertRaises(ValueError):
            c.collect({-1:docs,0:docs})
        with self.assertRaises(ValueError):
            o.compare((triple,triple),(triple,triple),(c.PROFILE,c.PROFILE))

    def test_other_policy_same_inputs(self):
        docs = c.read(c.HERE/'pilot.json')
        new = c.collect({-1:docs})[2]
        peer = c.previous.inputs({})[0]
        self.assertEqual(c.pairing.sites(peer[0]),c.pairing.sites(new[0]))
        wrong = deepcopy(peer[0])
        wrong['starts'][0]['rgb']['agentview'] = '0'*64
        with self.assertRaisesRegex(ValueError,'camera'):
            o.compare(((wrong,*peer[1:]),peer),(new,new),(c.previous.RESPONSE,c.PROFILE))
