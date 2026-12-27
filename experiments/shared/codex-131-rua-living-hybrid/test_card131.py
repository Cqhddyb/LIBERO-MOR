"""Conformance for the policy-independent join, including honest failures and missing controls."""
from dataclasses import replace
import unittest
import card131 as c
from vla_diag_rua_skill_join import Attempt, Control, compare


class Join(unittest.TestCase):
    def setUp(self):
        self.x = Control('workspace','apple','box','pick','end',True)
        self.y = Attempt('workspace','apple','box','pick','end',True,'first','apple','box',False,True)

    def test_interrupted_not_automatically_recoverable(self):
        failed = replace(self.y,request='second',motion='new',fault_arm=True,unchanged_suffix=False,strict=False)
        doc = compare([self.x],[self.y,failed])
        self.assertEqual(doc['distinct_references'],1)
        self.assertEqual(doc['fixed_pass_agent_fail']['both_selected'],1)
        self.assertEqual(doc['strict_given_fixed_pass']['rate'],.5)
        self.assertEqual(doc['exact_unchanged_motions'],1)
        with self.assertRaises(ValueError):
            replace(failed,unchanged_suffix=True)

    def test_no_skill_or_no_success(self):
        with self.assertRaises(ValueError):
            compare([], [self.y])
        with self.assertRaises(ValueError):
            replace(self.x,strict=None)
        no = compare([replace(self.x,strict=False)], [replace(self.y,strict=False)])
        self.assertIsNone(no['strict_given_fixed_pass']['rate'])

    def test_invalid_not_a_wrong_selection(self):
        bad = replace(self.y,pick=None,unchanged_suffix=False,strict=False)
        lost = compare([self.x],[bad])['fixed_pass_agent_fail']
        self.assertEqual([lost[k] for k in ('invalid_pick','other_pick')],[1,0])

    def test_selected_pick_is_not_the_requested_pick(self):
        other = replace(self.x,target='cup',prefix='cup-prefix',motion='cup-end')
        a = replace(self.y,pick='cup',prefix='cup-prefix',motion='cup-end',strict=False)
        b = replace(a,target='cup',request='second',strict=True)
        doc = compare([self.x,other],[a,b])
        self.assertEqual(doc['fixed_pass_agent_fail']['other_pick'],1)
        with self.assertRaises(ValueError):
            compare([self.x,other],[replace(a,prefix='pick'),b])

    def test_contradictions(self):
        for x in (replace(self.y,site='other'),replace(self.y,motion='alternate'),replace(self.y,strict=False)):
            with self.assertRaises(ValueError):
                compare([self.x],[x])
        with self.assertRaises(ValueError):
            compare([self.x],[self.y,self.y])
        with self.assertRaises(ValueError):
            compare([self.x,replace(self.x,destination='plate',prefix='other')],[self.y])

    def test_unknown_loss_is_not_retention(self):
        self.assertEqual(c.observed_rate([True,None,False]),dict(n=1,d=2,rate=.5))
        self.assertIsNone(c.observed_rate([None,None])['rate'])
        with self.assertRaises(ValueError):
            c.observed_rate([1,0])

    def test_withhold_on_partial(self):
        with self.assertRaisesRegex(ValueError,'missing trial'):
            c.summary(dict(protocol=c.room.PROTOCOL,frozen=c.FROZEN,records=[],gates={}))


class Evidence(unittest.TestCase):
    def test_card_and_ledger(self):
        card,items = c.checked_data()
        self.assertEqual((len(items),card['agent_calls'],card['unique_fixed_controls']), (40,160,20))
        for split,n in [('dev',8),('transfer',32)]:
            p = card[split]
            self.assertEqual((p['grants'],p['returned'],p['actionable_returns']), (3*n,3*n,2*n))
            self.assertEqual(p['agent']['update_pairs']['matched'],n//2)
            self.assertEqual(p['agent']['release_pairs']['matched'],n//2)

    def test_earlier_tool_image_cannot_replace_current_image(self):
        item = c.json.loads(c.gzip.decompress((c.HERE/'episodes.json.gz').read_bytes()))['records'][0]
        item['row']['online']['decisions'][0]['rgb'][0] = 'a'*64
        with self.assertRaisesRegex(ValueError,'wrong initial'):
            c.host.validate(0,item)


if __name__ == '__main__':
    unittest.main()
