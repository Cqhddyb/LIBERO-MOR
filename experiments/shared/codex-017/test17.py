"""Boundary cases for the two clocks and two camera streams."""
from copy import deepcopy
import unittest
from score_camera17 import check_views, effects, interaction
from timing17 import endpoints, window
from sweep17 import reason


class Timing(unittest.TestCase):
    def test_followup(self):
        self.assertEqual(endpoints('entry100',(180,135)), (280,235))
        self.assertEqual(endpoints('entry100',(180,136)), 'short_followup')
        self.assertEqual(endpoints('entry100',(181,135)), 'short_followup')

    def test_missing(self):
        self.assertEqual(endpoints('entry20',(None,10)), 'no_natural_entry')
        self.assertEqual(endpoints('entry20',(10,None)), 'no_handoff_entry')
        self.assertEqual(endpoints('entry20',(None,None)), 'neither_entered')
        self.assertEqual(endpoints('physical280',(None,None)), (280,170))
        self.assertEqual(endpoints('autonomous235',(None,None)), (235,235))

    def test_tenth_step(self):
        self.assertFalse(window([0]+[1]*10,'0'*11,10)['relaxed'])
        self.assertTrue(window([0]+[1]*10,'0'*11,11)['strict'])
        with self.assertRaises(AssertionError):
            window([1]*9,'0'*9,9)

    def test_mixed(self):
        for code in '01234567':
            r = window([1]*10, '2'*9+code,10)
            self.assertEqual((r['strict'],r['relaxed']), (0,int(code in '02')))
        self.assertEqual(reason([1]*10,'0'*8+'21'),'target_basket')
        self.assertEqual(reason([1]*10,'0'*9+'6'),'basket_other')
        self.assertEqual(reason([0]+[1]*9,'0'*10),'outside')


def cameras():
    own, normal = list('abcde'), list('vwxyz')
    paths = {}
    for arm, views in zip('ABCEFG',('vwxyz','abcde','vwxyz','vwcde','awcde','vbcde'),strict=True):
        paths[arm] = dict(queue=1, prefix=1, sent8=1, next8='0'*64, shown=list(views),
                          observed=normal if arm=='A' else own)
        if arm in 'FG':
            paths[arm].update(trace='0'*64,policy235='0'*64,sent235='0'*64)
    return paths


class Inputs(unittest.TestCase):
    def test_channel_swap(self):
        p = cameras()
        check_views(p,deepcopy(p))
        p['F']['shown'],p['G']['shown'] = p['G']['shown'],p['F']['shown']
        with self.assertRaises(AssertionError):
            check_views(p,p)

    def test_state_leak(self):
        p = cameras()
        p['F']['shown'][2] = p['A']['shown'][2]
        with self.assertRaises(AssertionError):
            check_views(p,p)

    def test_distinct_prefix(self):
        p = cameras()
        p['G']['prefix'] = 2
        with self.assertRaises(AssertionError):
            check_views(p,p)

    def test_contrasts(self):
        paths = cameras()
        g = {}
        for arm, result in zip('BFGE',(1,0,0,0),strict=True):
            p = paths[arm]['shown']
            g[arm] = dict(model='oft',task=3,confirmed=1,regrasp=result,relift=0,strict=0,
                          relaxed=0,touch=result,external=p[0],wrist=p[1],next8=arm)
        def wanted(x):
            return x['model']=='oft' and x['outcome']=='regrasp' and x['subset']=='all'
        rows = {r['pair']:r for r in effects([g]) if wanted(r)}
        self.assertEqual([rows[k]['gain'] for k in ('B-G','F-E','B-F','G-E')],[1,0,1,0])
        self.assertEqual([rows[k]['changed_wrist'] for k in ('B-G','F-E','B-F','G-E')],[0,0,1,1])
        self.assertEqual(next(r['total'] for r in interaction([g]) if wanted(r)),1)


if __name__ == '__main__':
    unittest.main()
