from copy import deepcopy
import unittest

import card152 as c
from card152 import rotation as r


class ThreeRoles(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.studies = c.studies()
        cls.keys = r.roster(cls.studies)
        cls.reference = c.reference()
        cls.models = [v['snapshot'] for v in c.e.proof()['arms']]

    def test_invariant_to_arm_order(self):
        self.assertEqual(c.digest(r.roster(self.studies[::-1])),c.ROLES)
        self.assertEqual(len(self.keys),len(self.reference))
        self.assertEqual(sum(a['strict'] for a in self.reference.values()),37)
        for k,meta in self.keys.items():
            self.assertEqual(meta['target_held'],self.keys[meta['mate']]['partner_held'])
            self.assertEqual({meta[q] for q in r.ROLES},set(self.models))

    def test_same_image_not_same_request(self):
        failure = dict.fromkeys(r.FLAGS,False)
        failure.update(choice='none',strict20=None)
        success = dict(failure,choice='requested',strict=True,grasp=True)
        rows = {m:{k:failure for k in self.keys} for m in self.models}
        # Only commands for the designated withheld target succeed. Their mates must not.
        for k,meta in self.keys.items():
            rows[meta['target_held']][k] = success
        stats = r.report(self.studies,rows,reference=self.reference)
        self.assertEqual(stats['source_starts'],30)
        self.assertEqual(stats['packets'],60)
        self.assertEqual(stats['all']['levels']['target_held']['strict'],120)
        self.assertEqual(stats['all']['same_frame']['both_pass']['strict'],0)
        self.assertEqual(stats['all']['same_frame']['control_to_held']['strict']['gained'],120)
        self.assertEqual(stats['all']['same_request']['reference_to_target_held']['strict']['gained'],83)
        rows[self.models[0]].pop(next(iter(self.keys)))
        self.assertRaises(ValueError,r.report,self.studies,rows)

    def test_switched_model_budget_or_packet(self):
        self.assertRaises(ValueError,r.roster,[self.studies[0]]*3)
        for change in ('model','seed','geometry_sha256'):
            x = deepcopy(self.studies[0][0])
            if change=='model':
                x['contrast']['training'][change] = 'other'
            for v in x['contrast']['requests']:
                v[change] = {'model':'other','seed':123,'geometry_sha256':c.digest('other')}[change]
            self.assertRaises(ValueError,r.roster,[(x,c.digest(x))]+self.studies[1:])

    def test_missing_event(self):
        ex = next(iter(self.reference.values()))
        for changes in (dict(first=True),dict(strict=None),dict(followed=False,strict20=False),
                        dict(choice='none',grasp=True),dict(lost=True,strict=True)):
            self.assertRaises(ValueError,r.check_event,dict(ex,**changes))


if __name__=='__main__':
    unittest.main()
