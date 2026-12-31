"""Dry records: choose the first listed entry, never use model or actual media."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parent))
import read397 as a
from read397 import pin,sha


class Recount(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        spec = a.plan()
        cls.reg = spec['registration']
        cls.ledger = dict(registration=cls.reg,records=[])
        cls.evidence = []
        checks = a.read(a.HERE/'gate.json')['checks']
        for case,k in zip(a.inputs()[0],cls.reg['keys'],strict=True):
            value = a.src.sdk.menu(case['index'])[int(case['reverse'])]
            r = checks[int(value=='far')]
            turn = dict(header=case['header'],packet=case['packet'],value=value,wait_ns=5)
            cls.ledger['records'].append(dict(key=k,turn=turn))
            cls.evidence.append(dict(turn,wait_ns=4,ns=2,generated=len(r['generated']),length=224,
                                     input_tokens=pin(1),output_tokens=pin(r['generated']),response=sha(r['text'].encode())))

    def test_first(self):
        s = a.recount(self.ledger,self.evidence,pin(self.ledger))
        self.assertEqual(s['card']['starts']['all_first'],32)
        self.assertEqual(s['comparison']['robust_questions']['only_8b'],0)
        self.assertEqual(s['comparison']['first_twice']['only_8b'],3)
        self.assertEqual(s['card']['questions']['original'],32)
        self.assertEqual(s['card']['questions']['reversed'],32)

    def test_integrity(self):
        self.assertRaises(ValueError,a.recount,self.ledger,self.evidence,pin(0))
        for k,v in [('ns',5),('wait_ns',6),('output_tokens',pin([])),('packet',pin(1)),('value',False)]:
            seq = deepcopy(self.evidence)
            seq[0][k] = v
            self.assertRaises(ValueError,a.recount,self.ledger,seq,pin(self.ledger))
        for records in (self.ledger['records'][1:],self.ledger['records'][::-1]):
            d = dict(self.ledger,records=records)
            self.assertRaises(ValueError,a.recount,d,self.evidence,pin(d))

    def test_no_frame_omissions(self):
        r = a.inputs()[2]['rows']
        self.assertRaises(ValueError,a.compare,r,r[1:])
        self.assertRaises(ValueError,a.compare,r,r[1:]+[r[1]])
        self.assertEqual(a.compare(r,r)['robust_questions']['both'],2)


if __name__=='__main__':
    unittest.main()
