import copy
import unittest

from reset_census import bank, key, prior, schedule, summary


class CensusTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.previous=prior()
        cls.jobs=schedule(cls.previous)
        # Only use a copied shape for synthetic receipt tests. No simulation.
        cls.fresh=[dict(**key(bank.SCENES[scene],i),branches=copy.deepcopy(cls.previous['rows'][0]['branches']))
                   for scene,i in cls.jobs]

    def test_coverage(self):
        s=summary(self.previous,self.fresh)
        self.assertEqual((s['accepted'],s['scenes_all_five'],s['new_environments']),(900,180,1760))
        self.assertEqual(s['failures'],{})
        old={r['start_id'] for r in self.previous['rows']}
        self.assertFalse(old.intersection(r['start_id'] for r in self.fresh))

    def test_reject_unbound_records(self):
        for sample in (self.fresh[:-1],[self.fresh[1],*self.fresh[1:]],
                       [dict(self.fresh[0],pair_sha256='0'*64),*self.fresh[1:]],
                       [dict(self.fresh[0],pixels=[]),*self.fresh[1:]]):
            with self.assertRaises(ValueError): summary(self.previous,sample)

    def test_keep_both_failures(self):
        rows=copy.deepcopy(self.fresh)
        rows[0]['branches'][0]={'exception':'ValueError'}
        rows[1]['branches'][1]['contact']=[[1,3]]
        s=summary(self.previous,rows)
        self.assertEqual((s['accepted'],s['branch_passes'],s['equal_handover']),(898,1798,899))
        self.assertEqual(len(s['failures']),2)
