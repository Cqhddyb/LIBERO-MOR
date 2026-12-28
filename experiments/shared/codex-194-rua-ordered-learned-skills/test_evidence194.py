import unittest

import card194 as c


class OrderedEvidence(unittest.TestCase):
    def test_complete_orders_and_counts(self):
        d = c.check()
        self.assertEqual(c.sha(c.encode(d)),'aa370954af1a5c4440c9af275c587856c6dc476fe8a88daba59034abb4d076a1')
        self.assertEqual((d['starts'],d['verified_pairs'],d['pending']),(8,11,[]))
        s = d['scores']
        self.assertEqual(s['paired']['strict']['neither'],11)
        self.assertEqual(s['paired']['first_lost'],dict(both=2,sentence_only=3,reverse_only=3,neither=3))
        a = s['arms']['all']
        self.assertEqual((a['retained'],a['lost'],a['eligible']),(12,10,22))
        self.assertEqual(a['at_end'],dict(both=0,only_first=12,only_second=1,neither=9))
        self.assertEqual(a['counts']['prefix_match'],22)
        self.assertEqual(a['grants']['queries'],1232)
        self.assertEqual(a['grants']['returned']-a['grants']['actionable'],a['n'])

    def test_missing_and_failed_prefix(self):
        parts = c.load()
        removed = parts.pop(2)
        self.assertEqual(c.collect(parts)['pending'],c.p.slots(2))
        parts[2] = removed
        removed[0]['prefix']['states']='a'*64
        self.assertRaises(ValueError,c.collect,parts)
