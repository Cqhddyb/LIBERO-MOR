import copy
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import views501 as v


class TestPanel(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.p = v.locked()
        cls.z = v.eligible()[1][0]

    def test_roles(self):
        for j in (0,1):
            for name in v.NAMES[j]:
                p = [x for x in self.p['rows'] if x['pair'][j]==name]
                self.assertEqual(len({(x['room'],x['pair'][1-j],x['sign']) for x in p}),16)
                for x in p:
                    self.assertIn('the '+v.task.atlas.label(name)+' and lift',v.generate(x['index'],j)[0]['instruction'])

    def test_invalid(self):
        for i,j in ((-1,0),(32,0),(0,2),(True,0),(0,False)):
            with self.assertRaises(ValueError):
                v.generate(i,j)

    def test_thresholds(self):
        z = copy.deepcopy(self.z)
        z['pixels'][:2] = [12,12]
        v.check_screen(z,1)
        for j in (0,1):
            z['pixels'][j] = 11
            with self.assertRaises(ValueError):
                v.check_screen(z,1)
            z['pixels'][j] = 12
        for k,u in (('shift_um',5001),('surface',False),('contact',True),('angle_mdeg',5001)):
            with self.assertRaises(ValueError):
                v.check_screen(dict(z,start=dict(z['start'],**{k:u})),1)

    def test_confounded(self):
        d = dict(permit=v.digest(v.ticket(self.p)),views=[dict(key=x['key'],sign=x['sign'],screen=self.z)
                                                          for x in self.p['rows']])
        with self.assertRaisesRegex(ValueError,'non-independent'):
            v.verify(self.p,d)

    def test_pairs(self):
        rows = self.p['rows']
        self.assertEqual(len({x['key'] for x in rows}),32)
        for a,b in zip(rows[::2],rows[1::2],strict=True):
            self.assertEqual((a['room'],a['pair'],a['sign']),(b['room'],b['pair'],-b['sign']))


if __name__=='__main__':
    unittest.main()
