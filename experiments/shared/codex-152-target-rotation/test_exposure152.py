from copy import deepcopy
import unittest

import exposure152 as x
from exposure152 import p,receipts,gate


class Eligibility(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.proof,cls.inputs = x.check()

    def test_matching(self):
        for h,r in enumerate(self.inputs):
            self.assertEqual(self.proof['pairs'][h]['co_visible_front_wrist'],[40,(40,36,36)[h]])
            self.assertEqual(self.proof['pairs'][h]['paired_training_starts_range'],[10,10])
            audit = gate.audit(r,self.proof['pairs'][h]['visibility'])
            self.assertEqual(audit['visible_pairs'],40)
            self.assertEqual(audit['model_scores'],0)
            rows = r['contrast']['training']['samples']
            keys = p.pool.selected(h)
            for row,key in zip(rows,keys,strict=True):
                self.assertEqual(row['example']['target'],p.DEV[p.corpus.target_id(key)])
                self.assertNotEqual(row['example']['target'],p.DEV[h])
                self.assertEqual(row['count'],60)

    def test_fail_closed(self):
        for what in ('view','budget','start','target','sensor'):
            r = deepcopy(self.inputs[0]); c = r['contrast']
            if what=='view':
                c['requests'][0]['geometry_sha256'] = p.digest('switched')
            if what=='budget':
                c['requests'][0]['ticks'] += 1
            if what=='start':
                c['training']['samples'][0]['example']['start'] = '40'
            if what=='target':
                c['training']['samples'][0]['example']['target'] = p.DEV[0]
            if what=='sensor':
                r['views'][0]['sensor'] = p.digest('off')
            self.assertRaises(ValueError,x.summarize,0,r)

    def test_matched_training(self):
        runs = p.read(p.HERE/'training.json')
        for field in ('noise','snapshot','schedule','views','gate','updates'):
            r = deepcopy(runs)
            r[0][field] = {'noise':p.digest(123),'views':r[0]['views'][:-1],'updates':299}.get(field,r[1][field])
            self.assertRaises(ValueError,receipts.verify,r)


if __name__=='__main__':
    unittest.main()
