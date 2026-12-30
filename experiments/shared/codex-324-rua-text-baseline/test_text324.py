from pathlib import Path
from unittest.mock import patch
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import freeze324 as f
from freeze324 import baseline as b

ONE = 'put the black bowl in the wooden tray and the porcelain mug in the basket'
TWO = 'put the black bowl in the basket and the porcelain mug in the wooden tray'


class TestText(unittest.TestCase):
    def test_requested_route_is_read_from_user(self):
        self.assertEqual(b.destination(ONE),'basket')
        self.assertEqual(b.destination(TWO),'tray')
        for bad in (None,ONE+' ',ONE.replace('basket','wooden tray'),ONE+' and the box in the basket',{'id':ONE}):
            self.assertRaises(ValueError,b.destination,bad)

    def test_ties_and_unseen_wait(self):
        policy,_ = b.fit([(ONE,True,False),(ONE,False,True),(TWO,False,True)])
        self.assertEqual(b.decide(ONE,policy),dict(first='wait',second='basket'))
        self.assertEqual(b.decide(TWO,policy),dict(first='retry',second='tray'))
        self.assertEqual(b.decide(TWO.replace('black bowl','other bowl'),policy),dict(first='wait',second='tray'))
        self.assertRaises(ValueError,b.fit,[(ONE,True,None)])
        self.assertRaises(ValueError,b.decide,TWO,dict(policy,slot=4))
        self.assertRaises(TypeError,b.decide,TWO,policy,True)

    def test_no_target_output_used(self):
        original = Path.read_bytes
        def guard(path):
            if path.parent==f.panel.CONTROL and path.suffix in ('.json','.gz'):
                raise AssertionError('accessed target outcomes')
            return original(path)
        with patch.object(Path,'read_bytes',guard):
            doc,policy,answers = f.verify()
            self.assertFalse(doc['target_outcomes_read'])
            self.assertEqual(sum(doc['overlap'].values()),0)
            self.assertEqual(len(answers),640)
            for q,r in zip(f.target(),answers,strict=True):
                self.assertEqual(r['input'],f.pin(q))
                self.assertEqual(r['second']=='basket',q['goal'][-1]=='r')
                self.assertEqual(r['first']=='retry',q['instruction'] in policy['retry'])
                if not r['seen']:
                    self.assertEqual(r['first'],'wait')


if __name__=='__main__':
    unittest.main()
