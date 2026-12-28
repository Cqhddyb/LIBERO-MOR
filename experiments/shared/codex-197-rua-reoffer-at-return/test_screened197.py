import unittest

import screened197 as s


class CompletePairs(unittest.TestCase):
    def test_failed_endpoint_retained_only_in_ledger(self):
        d = s.check()
        self.assertEqual(s.sha(s.encode(d)),'c180bde42501781df30e3cef7e4a68a86422375d0b5c537fa03229321f024358')
        self.assertIsNone(d['full_score'])
        self.assertEqual((d['new_physical'],d['prior_holds'],d['quarantine'],len(d['ledger'])),(94,2,[84],96))
        self.assertEqual(d['ledger']['84']['status'],'quarantined_device_end')
        self.assertTrue(all(d['ledger'][str(i)]['status']=='withheld_pair' for i in (85,86,87)))
        a = d['sensitivity']
        self.assertEqual((a['requests'],a['returns'],a['starts']),(23,46,22))
        for i in (42,43):
            self.assertNotIn(s.p.locked()[0]['anchors'][i]['receipt'],a['by_return'])
        self.assertEqual(a['scores']['matched_origin']['returns'],32)
        self.assertEqual(a['new_costs']['retry']['complete_calls'],1288)

    def test_intervention_denominators(self):
        scores = s.check()['sensitivity']['scores']
        self.assertEqual((scores['tbd']['strict']['only_retry'],scores['molmo']['strict']['only_hold']),(5,3))
        self.assertEqual((scores['positive']['strict']['neither'],scores['negative']['strict']['neither']),(1,18))
        x = scores['all']['strict']
        self.assertEqual(x,scores['all']['supported'])
        self.assertEqual((x['both'],x['only_hold'],x['only_retry'],x['neither']),(19,3,5,19))
        self.assertEqual((x['always_hold'],x['always_retry'],x['oracle']),(22,24,27))

    def test_no_changing_or_dropping_attempts(self):
        parts = s.load()
        parts.pop(5)
        d,data = s.collect(parts)
        self.assertEqual(d['pending'],s.p.slots(5))
        self.assertIsNone(data)
        self.assertIsNone(d['sensitivity'])
        parts[4][8]['exclusive_at_end'] = True
        self.assertRaises(ValueError,s.collect,parts)
