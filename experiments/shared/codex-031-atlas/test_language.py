from dataclasses import replace
import json
import unittest

from language_audit import HERE, audit_language, bank, check_group, language, truth_table


class LanguageTest(unittest.TestCase):
    def setUp(self):
        self.scene = bank.SCENES['kitchen--butter--red_coffee_mug']
        self.group = list(language.requests(self.scene,1))
        self.row = next(r for r in self.group if r.kind=='ambiguous_target')
        self.single = dict(ap=True,ar=False,bp=False,br=False)

    def test_manifest(self):
        self.assertEqual(audit_language(),json.loads((HERE/'language.json').read_bytes()))
        self.assertEqual(truth_table(self.group),32*16+8*2*16)

    def test_set_valued(self):
        a=self.row.score(self.single)
        self.assertIsNone(a['determinate_goal_met'])
        self.assertEqual(a['status'],'one_option')
        b=self.row.score(dict(self.single,bp=True))
        self.assertTrue(b['compatible'] and b['multiple_options'])
        self.assertIsNone(b['determinate_goal_met'])
        self.assertIsNone(language.summary([a,b])['after_reply']['rate'])
        self.assertEqual(language.summary([a,b])['unresolved_both']['k'],1)

    def test_confirmation_is_bound(self):
        yes=self.row.score(self.single,asked=True,clarified='ap')
        no=self.row.score(self.single,asked=True,clarified='bp')
        self.assertEqual(yes['status'],'requested_only')
        self.assertEqual(no['status'],'competitor_only')
        self.assertEqual(language.summary([yes,no])['after_reply']['rate'],.5)
        for args in (dict(clarified='ap'),dict(asked=True,clarified='ar'),dict(asked=1)):
            with self.assertRaises(ValueError): self.row.score(self.single,**args)
        with self.assertRaises(ValueError): self.row.confirmation('ar')
        with self.assertRaises(ValueError): self.group[0].score(self.single,asked=True,clarified='ap')

    def test_clean_reference(self):
        q=language.choice(self.scene.id,1,'correct_target--ap')
        self.assertEqual(q.competitors,('bp',))
        self.assertEqual(q.score(dict(self.single,bp=True))['status'],'both')
        self.assertEqual(q.score(dict(self.single,ap=False,bp=True))['status'],'competitor_only')
        self.assertTrue(q.metadata()['allowed'][0].endswith('--s1--ap'))
        with self.assertRaises(ValueError): q.score({'ap': True})
        with self.assertRaises(ValueError): q.score(dict(self.single,br=0))
        with self.assertRaises(ValueError): language.choice(self.scene.id,1,'new-goal')

    def test_crossed_labels_or_order(self):
        for changes in (dict(allowed=('ap',)),dict(mention_order=('bp','ap')),dict(allowed=('ap','ar')),
                        dict(init=2),dict(wording=self.group[0].wording),dict(wording='read task_id')):
            group=[replace(r,**changes) if r==self.row else r for r in self.group]
            with self.assertRaises(ValueError): check_group(self.scene,1,group)

    def test_both_subgoals_required(self):
        q=language.choice(self.scene.id,1,'reverse_clauses--ap-br')
        self.assertFalse(q.score(self.single)['determinate_goal_met'])
        self.assertTrue(q.score(dict(self.single,br=True))['determinate_goal_met'])
        self.assertEqual(q.score(dict(ap=False,ar=True,bp=True,br=False))['status'],'competitor_only')
