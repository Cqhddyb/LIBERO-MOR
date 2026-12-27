"""Check the opportunities behind the reported results, independently of summary arithmetic."""
from collections import Counter
import unittest

from plan172 import HERE, locked, read
from receipts172 import load


class Evidence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.card = read(HERE/'card.json','577e9d1bae7062eb105959bb72a3e71ee93153e0cdf1572159d64990a016c9a1')
        cls.status,cls.docs = load()

    def test_checked_shards(self):
        self.assertEqual(self.status['bindings'],self.card['bindings'])
        self.assertEqual(len(self.status['bindings']),7)
        self.assertEqual((len(self.docs),len(self.status['pending'])),(316,0))
        self.assertEqual(len({doc['result']['key'] for doc in self.docs.values()}),316)

    def test_distinct_success_rules(self):
        p = [d['result']['physical']['process'] for d in self.docs.values()]
        self.assertEqual(Counter((x['terminal']['strict'],x['quality']['tolerant']) for x in p),
                         {(True,True):32,(True,False):1,(False,True):8,(False,False):275})
        ever = [x['terminal'] for x in p if x['terminal']['strict_first'] is not None]
        self.assertEqual((len(ever),sum(not t['strict'] for t in ever)),(48,15))
        self.assertEqual(sum(t['strict20'] is not None for t in ever),46)

    def test_one_pair_is_not_an_architecture_result(self):
        comparison = self.card['scores']['comparison']
        group = [r for r in comparison['sentences'] if r['layer']=='matched']
        self.assertEqual(Counter(sum(r['singles']['strict']) for r in group),{0:128,1:33,2:1})
        hit, = [r for r in group if all(r['singles']['strict'])]
        self.assertFalse(hit['joint']['strict'])
        self.assertEqual(hit['singles']['local'],[True,False])
        self.assertFalse(any(all(r['singles']['local']) for r in group))
        self.assertIsNone(comparison['by_layer']['matched']['strata']['local'][2]['joint_pass']['rate'])
        second = hit['goal'].split('-')[1]
        job, = [j for j in locked()[0]['jobs'] if (j['scene'],j['init'],j['goal'])==(hit['scene'],hit['init'],second)]
        endpoint = self.docs[job['slot']]['result']['physical']['endpoint']
        self.assertTrue(endpoint['predicates'][second])
        self.assertFalse(endpoint['supported'][second])
        self.assertEqual(endpoint['window'][3],'1133333333')
