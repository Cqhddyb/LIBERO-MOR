from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import stats332 as stats
from stats332 import card
from test_score332 import fake


class Clusters(unittest.TestCase):
    def test_nearest_and_ratio(self):
        self.assertEqual(stats.nearest(range(10_000)),[249,9749])
        self.assertIsNone(stats.nearest([]))
        self.assertEqual(stats.summarize([dict(n=3,small=3,large=0),dict(n=1,small=0,large=1)])['rates'],
                         dict(small=0.75,large=0.25,difference=-0.5))
        self.assertIsNone(stats.summarize([])['rates']['difference'])

    def test_sparse_empty_and_paired(self):
        one = dict(n=1,small=1,large=1)
        full = {i:one for i in range(44)}
        out = stats.bootstrap(list(range(44)),dict(sparse={1:one},empty={},full=full))
        self.assertEqual(out['empty']['empty'],10_000)
        self.assertGreater(out['sparse']['empty'],0)
        self.assertIsNone(out['sparse']['percentile95']['small'])
        self.assertEqual(out['full']['percentile95']['difference'],[0,0])
        self.assertEqual(out['full']['percentile95']['large'],[1,1])
        self.assertRaises(ValueError,stats.bootstrap,list(range(43)),dict(x=full))

    def test_duplicate_synthetic_supervisor(self):
        bank = card.b.r.reference.card.grid(card.receive.reference())
        groups = card.required(bank)
        values,flags = card.analyze(fake(bank),bank,groups)
        rate = values['score']['total']['strict']
        actual = card.pairs.transition((v['strict'],v['strict']) for v in flags.values())
        req = card.pairs.transition([(False,False)]*57)
        match = dict(changes=dict(strict=actual),required_both_commands_and_completed=dict(fixed_goal=dict(strict=req)))
        doc = stats.sensitivity(flags,flags,groups,match)
        self.assertEqual(doc['counts']['strict']['full']['small'],rate)
        self.assertEqual(doc['counts']['required']['full']['n'],57)
        self.assertEqual(len(doc['counts']['required']['objects']),44)
        self.assertEqual(doc['bootstrap']['required']['contributing_clusters'],10)
        self.assertEqual({k:r['n'] for k,r in doc['counts']['required']['tables'].items()},
                         dict(kitchen=18,living=10,main=15,study=14))
        self.assertEqual(doc['counts']['strict']['omit']['living']['n'],640-132)
        self.assertEqual(doc['bootstrap']['required']['percentile95']['difference'],[0,0])
        match['changes']['strict']['small'] += 1
        self.assertRaises(ValueError,stats.sensitivity,flags,flags,groups,match)


if __name__=='__main__':
    unittest.main()
