from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parent))
import score297 as s
from score297 import p, read, HERE, pin


class TestPartialCard(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = s.validate()
        cls.doc = s.card(cls.data)

    def test_seal(self):
        self.assertEqual(pin(self.doc),'ae894aa50d5e4d95ce0cc0e0a4b8f0921172d82374d39f4bd793dfeb188f56cd')
        self.assertEqual(self.doc,read(HERE/'card.json'))
        self.assertIsNone(self.doc['complete_validation_score'])

    def test_independent_last_ten(self):
        # Ignore both precomputed scores and the side word in the view ledger. Use
        # the verified physical crossing, the ordered training action and raw masks.
        _,jobs,views,rows = self.data
        ledgers = read(HERE/'partial-choices.json')
        for arm,ledger in ledgers.items():
            for rule in ('copy','exclude','correct_side'):
                singles = {k:0 for k in s.BLOCKS}
                pairs = singles.copy()
                for i,j in enumerate(jobs):
                    seen = [p.group(n)==arm for n in p.pair(j)]
                    group = ['both_held','mixed','both_supervised'][sum(seen)]
                    wins = 0
                    for role in (0,1):
                        d = ledger['decisions'][2*i+role]
                        side = ledger['model']['samples'][d['nearest']][-1]=='positive'
                        if rule=='exclude' and not seen[role]:
                            side = not side
                        if rule=='correct_side':
                            side = role ^ j['layout']
                        tick = rows[i*2+int(side)]['physical']['events']
                        if tick['goal'][role][-10:]=='1'*10 and all(f[-10:]=='0'*10 for f in tick['fingers']):
                            wins+=1
                    singles[group]+=wins
                    pairs[group]+=int(wins==2)
                for k in s.BLOCKS:
                    out = self.doc['arms'][arm][rule][k]
                    self.assertEqual(out['singles']['counts']['strict'],singles[k])
                    self.assertEqual(out['paired']['counts']['strict'],pairs[k])

    def test_exclusion_bounds(self):
        for k,arm in self.doc['arms'].items():
            r = arm['exclude']
            self.assertEqual(r['mixed']['held']['possible_counts']['strict'],[27,28])
            self.assertEqual(r['both_held']['paired']['possible_counts']['strict'],[0,0 if k=='X' else 2])
            self.assertEqual(arm['copy']['mixed']['held']['possible_counts']['strict'],[4,5])
            self.assertEqual(r['both_held']['paired']['identical_choices'],8 if k=='X' else 6)

    def test_missing_is_not_invalid(self):
        _,jobs,views,_ = self.data
        template = s.blank(views,jobs)
        v = s.assess(self.data,template)[0]['all']
        self.assertEqual(v['singles']['invalid'],90)
        self.assertEqual(v['singles']['missing'],6)
        self.assertEqual(v['singles']['counts']['strict'],0)
        self.assertEqual(v['paired']['possible_counts']['strict'],[0,3])
        key = next(iter(template))
        template[key] = None
        with self.assertRaises(ValueError):
            s.assess(self.data,template)
        del template[key]
        with self.assertRaises(ValueError):
            s.assess(self.data,template)

    def test_no_role_claims_for_external_workers(self):
        _,jobs,views,_ = self.data
        external = {q:'negative' for q in s.blank(views,jobs)}
        out = s.assess(self.data,external)[0]
        self.assertEqual(set(out),{'all'})
        self.assertEqual(out['all']['singles']['counts']['selected'],45)
        self.assertEqual(out['all']['paired']['counts']['selected'],0)


if __name__=='__main__':
    unittest.main()
