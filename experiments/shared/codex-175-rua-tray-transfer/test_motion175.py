from copy import deepcopy
import unittest

import motion175 as m
import routes175 as r


class Motion(unittest.TestCase):
    def test_disjoint(self):
        d = m.development()
        self.assertEqual(m.counts(d),dict(primary=4,added=4,blocked=0))
        self.assertEqual(len({x['key'] for x in d}),8)
        self.assertEqual([x['job']['goal'] for x in d if x['route']=='added'],['bp','br']*2)
        for x in d:
            self.assertEqual(x['key'],x['job'][x['route']])

    def test_no_substitution(self):
        p = m.read(m.HERE/'dev_vision.json',r.DEV)
        q = m.read(m.HERE/'dev_extra.json',m.DEV_EXTRA)
        for key,val in [('detected',False),('source','0'*64),('ns',0),('tag',q['rows'][1]['tag'])]:
            wrong = deepcopy(q)
            wrong['rows'][0][key] = val
            with self.assertRaises(ValueError):
                r.decisions('dev',p,wrong)
        q['rows'][0] = None
        with self.assertRaises(ValueError):
            r.decisions('dev',p,q)

    def test_end_and_incomplete(self):
        self.assertEqual([v['can_act'] for v in m.expected()],[True,True,False])
        self.assertEqual([v['remaining'] for v in m.expected()],[140,40,0])
        with self.assertRaises(ValueError):
            m.verify_panel(m.development(),[])
        d = dict(key=None,blocked=['blue_box'])
        self.assertIsNone(m.check(d,dict(decision=d)))
        with self.assertRaises(ValueError):
            m.check(d,dict(decision=d,motion={}))
