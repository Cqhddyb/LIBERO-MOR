import unittest
from unittest.mock import patch

import card185 as card
from card185 import combined as c, held, x


class Combined(unittest.TestCase):
    def setUp(self):
        self.a = held.control('A')['answers']
        self.b = dict.fromkeys(x.session.keys('all'),'B')

    def test_blind_control_matches_real_transport(self):
        result = card.control()
        self.assertEqual(result['questions'],654)
        t = result['reports']['transfer']
        self.assertEqual(t['scores']['correct']['complete_pairs']['n'],12)
        self.assertEqual(t['scores']['incorrect']['correct']['n'],0)
        self.assertEqual(t['scores']['unavailable']['invalid'],112)
        self.assertEqual(t['contrasts']['correct_to_incorrect']['changed']['n'],112)

    def test_roster_and_invalid(self):
        doc = c.combine(self.a,self.b)
        self.assertEqual(held.cli.score(doc,c.joint())['reports']['transfer']['states'],28)
        with self.assertRaises(ValueError):
            held.cli.score(dict(doc,roster=x.PIN),c.joint())
        for group in (self.a,self.b):
            key = next(iter(group))
            with self.assertRaises(ValueError):
                c.score(doc['answers']|{key:'AB'})

    def test_reuse_one_response_sheet_for_host_routing(self):
        from vla_diag_rua_reports import routing
        doc = c.combine(self.a,self.b)
        result = routing(doc)
        self.assertEqual(result['new_calls'],0)
        self.assertEqual(result['transfer']['rgb']['overall']['worker']['correct']['n'],56)
        doc['answers'].pop(next(iter(self.b)))
        with self.assertRaises(ValueError):
            routing(doc)

    def test_missing_control_or_report(self):
        for k in [held.panel.frozen()[0]['controls'][0],next(iter(self.b))]:
            a,b = self.a.copy(),self.b.copy()
            del (a if k in a else b)[k]
            with self.assertRaises(ValueError):
                c.combine(a,b)
            with self.assertRaises(ValueError):
                c.score(a|b)

    def test_detect_changed_baseline(self):
        actual = c.panel.score(self.b,self.a)
        actual['transfer']['scores']['original']['both_requests']['n'] += 1
        with patch.object(c.panel,'score',return_value=actual), self.assertRaisesRegex(ValueError,'baseline scoring'):
            c.score(self.a|self.b)
