import unittest

import import193 as bridge


class PublicRoundTrip(unittest.TestCase):
    def test_contact_union_never_guessed(self):
        self.assertEqual(bridge.contact_union({}),0)
        self.assertEqual(bridge.contact_union(dict(a=7)),7)
        self.assertEqual(bridge.contact_union(dict(a=10,b=8)),10)
        for ambiguous in [dict(a=3,b=6),dict(a=9,b=9),dict(a=True),dict(a=0)]:
            with self.assertRaises(ValueError):
                bridge.contact_union(ambiguous)

    def test_existing_response_recount(self):
        d = bridge.check()
        self.assertEqual(bridge.sha(bridge.encode(d)),'6998b9134504dbbdde0acd69cc3147262c8f9b800f6dd798944c33a06f553351')
        self.assertEqual((d['observations'],d['starts'],d['new_calls'],d['new_physical_trials']),(48,23,0,0))
        self.assertEqual((d['card']['questions'],d['card']['all']['correct_both_orders']),(122,4))
        self.assertEqual(d['contact_ticks']['0'],38)
        self.assertEqual(sum(d['contact_ticks'].values()),48)
