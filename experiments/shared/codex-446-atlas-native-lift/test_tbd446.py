"""Regression tests for path joining and read-only pilot aggregation."""
import copy
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parent))
from tbd446 import a,e,recount


class PilotEvidence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = a.design()
        cls.doc = a.opened('tbd','pilot')

    def test_join_not_subscript(self):
        jobs = e.remaining(self.data[1],'tbd')
        store = Path('synthetic-private-root')
        with patch.object(e.pilot,'original',return_value=None),patch.object(e,'inspect',side_effect=self.doc['units']) as check:
            self.assertEqual(e.check(self.data,'tbd','pilot',store),self.doc)
            self.assertEqual([c.args[0] for c in check.call_args_list],[store/j['key'] for j in jobs])

    def test_endpoints_not_process(self):
        result = recount(self.data,self.doc)
        self.assertIsNone(result['paired_score'])
        self.assertFalse(result['rest_authorized'])
        self.assertEqual([r['nominal20'] for r in result['rows']],[True,True,False,False])
        self.assertEqual([r['first_grasp'] for r in result['rows']],['neither']*2+['alternative']*2)
        self.assertEqual(result['summary']['stages']['touched'],0)
        self.assertEqual(result['summary']['clock']['calls'],96)

    def test_unbound(self):
        for key in ('missing','reverse','replay','command'):
            doc = copy.deepcopy(self.doc)
            if key=='missing':doc['units'].pop()
            if key=='reverse':doc['units'].reverse()
            if key=='replay':doc['units'][1]['replay']['attested'] = '0'*64
            if key=='command':doc['units'][2]['commitments'][0]['applied'] = '0'*64
            self.assertRaises(ValueError,recount,self.data,doc)
            self.assertRaises(ValueError,e.assess,self.data,'tbd','pilot',doc)


if __name__=='__main__':
    unittest.main()
