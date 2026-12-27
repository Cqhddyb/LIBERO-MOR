import unittest
from unittest.mock import patch

from test_run145 import mock
import suffix145 as s


class Quarantine(unittest.TestCase):
    def test_independent_of_outcomes(self):
        self.assertEqual(s.NEW,tuple(range(35,48)))
        self.assertEqual(s.r.trial(34)[-1],s.FAILED)
        rows = [mock(i) for i in range(34)]
        self.assertRaises(ValueError,s.incident,rows)
        with patch.object(s,'PREFIX',s.sha(s.encode(rows))):
            incident = s.incident(rows)
            self.assertIsNone(incident['model_outcome'])
            self.assertFalse(incident['resubmit'])
            self.assertNotIn(34,incident['untouched'])
            self.assertRaises(ValueError,s.incident,rows+[mock(34)])
            self.assertRaises(ValueError,s.incident,rows[::-1])

    def test_both_orders_quarantined(self):
        first = s.read(s.r.HERE/'incident.json')
        second = s.second_incident(first)
        self.assertEqual(second,s.read(s.r.HERE/'incident35.json'))
        self.assertEqual(second['untouched'],list(range(36,48)))
        self.assertEqual(len(set(second['starts'])),4)
        self.assertIsNone(second['model_outcome'])
        self.assertRaises(ValueError,s.second_incident,dict(first,slot=35))

    def test_busy_prefix_rejected(self):
        rows = [mock(i) for i in range(34)]
        rows[-1]['exclusive'] = False
        with patch.object(s,'PREFIX',s.sha(s.encode(rows))):
            self.assertRaises(ValueError,s.incident,rows)


if __name__=='__main__':
    unittest.main()
