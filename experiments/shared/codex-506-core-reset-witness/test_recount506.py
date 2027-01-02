from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import recount506 as r
import audit506 as audit


class Receipt(unittest.TestCase):
    def test_archive(self):
        d = r.build()
        self.assertEqual(d,audit.read(r.HERE/'report.json'))
        audit.verify(d)
        self.assertEqual(d['own_gates'],dict(exact=10,n=10))
        self.assertEqual(sum(v['tool']['starts']['exact'] for v in d['models'].values()),7*24)
        for bad in ('count','gate','pair','support','scope'):
            doc = deepcopy(d)
            m = doc['models']['pi05']
            if bad == 'count':
                m['tool']['starts']['exact'] -= 1
            elif bad == 'gate':
                m['own_gate'] = 1
            elif bad == 'pair':
                doc['public_intersections']['tool/fixture']['exact'] = 6
            elif bad == 'scope':
                doc['native_pace_checked'] = True
            else:
                m['tool_by_probe']['s0']['n'] += 1
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                audit.verify(doc)

    def test_panel(self):
        d = r.panel({'a':True,'b':True,'c':False},{'a':0,'b':0,'c':1})
        self.assertEqual(d,dict(conditions=dict(n=3,exact=2),starts=dict(n=2,exact=1)))
        with self.assertRaises(ValueError):
            r.panel({'a':True,'b':False},{'a':0,'b':0})
        self.assertIsNone(r.count([])['exact'])


if __name__=='__main__':
    unittest.main()
