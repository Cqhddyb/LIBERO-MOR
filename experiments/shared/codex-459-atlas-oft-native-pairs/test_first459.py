"""Recount only. Mutations use copies, never the original images or a worker."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parent))
import first459 as a


class ReleasedPair(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = a.panel.load((a.HERE/'pair.json').read_bytes())

    def checked(self,doc):
        # Source fields are those checked against the full immutable kit by the CLI.
        # These small fixtures only test the public reader's extra gates.
        tickets = [(x['receipt']['ticket'],None,type('Trial',(),{'goal':x['receipt']['result']['goal']}))
                   for x in self.doc['rows']]
        plan = {'jobs':range(410),'pilot_slots':range(12)}
        def full(record,row,ticket,h):
            return row['result']['online']['clock']['full']
        with patch.object(a.host,'roster',return_value=(plan,tickets)),patch.object(a.panel.receipts,'check',full):
            return a.check(None,doc)

    def test_absent_opportunities_and_partial_panel(self):
        d = self.checked(self.doc)
        self.assertEqual((d['starts'],d['verified_requests'],d['predictions']),(1,2,140))
        self.assertIsNone(d['score'])
        self.assertIsNone(d['pace'])
        for x in d['examples']:
            self.assertIsNone(x['strict20'])
            self.assertFalse(x['followed'])
            self.assertNotEqual(x['clock']['blocked_s'],x['worker_s'])

    def test_mismatches(self):
        for k,v in [('first_nonlanguage','0'*64),('replayed_separately',1),('worker_ms',[7]*69),
                    ('reset_exchange_ns',0),('exchange_ns',[True]*70)]:
            d = deepcopy(self.doc)
            d['rows'][1][k] = v
            with patch.object(a,'PAIR',a.pin(d)):
                self.assertRaises(ValueError,self.checked,d)
        d = deepcopy(self.doc)
        d['rows'][1]['clock']['requests_ns'][0][0]+=1
        with patch.object(a,'PAIR',a.pin(d)):
            self.assertRaises(ValueError,self.checked,d)


if __name__=='__main__':
    unittest.main()
