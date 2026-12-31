import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import menu395 as m


class Menu(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = m.roster()
        cls.gaps = {i:r['start']['gaps_um'] for i,r in enumerate(m.camera.panel())}
        cls.one = {r['request']:m.sdk.order.menu(r['index'])[0] for r in cls.rows}
        cls.two = {k:'near' if v=='far' else 'far' for k,v in cls.one.items()}
        cls.ok = {r['request']:'near' if cls.gaps[r['index']][r['first']]>0 else 'far' for r in cls.rows}

    def test_lines(self):
        for r in self.rows:
            i,j = r['index'],r['first']
            orig = m.src.sdk.prompt(i,j).splitlines()
            alt = m.sdk.prompt(i,j).splitlines()
            self.assertEqual(alt,[orig[n] for n in (0,1,3,2,4)])
            self.assertEqual(r['images'],m.camera.reference(i)['images'])

    def test_position(self):
        for a,b,k in ((self.one,self.two,'all_first'),(self.two,self.one,'all_last')):
            stats,_ = m.sdk.score(self.gaps,a,b)
            self.assertEqual(stats['starts'][k],32)
            self.assertEqual(stats['questions']['accuracy'],dict(lost=32,gained=32,both=0,neither=0))

    def test_location(self):
        stats,_ = m.sdk.score(self.gaps,self.one,self.one)
        self.assertEqual(stats['starts']['all_first'],0)
        self.assertEqual(stats['questions']['accuracy']['both'],32)
        self.assertEqual(stats['by']['side']['y-']['accuracy']['both'],32)

    def test_oracle(self):
        stats,_ = m.sdk.score(self.gaps,self.ok,self.ok)
        self.assertEqual(stats['starts']['all_correct'],32)
        self.assertEqual(stats['questions']['accuracy']['both'],64)
        self.assertRaises(ValueError,m.sdk.score,self.gaps,self.ok,{})

    def test_wrong_evidence(self):
        previous = [r for p in m.src.PHASES for r in m.read(m.PREV/(p+'.json'))['records']]
        self.assertRaises(ValueError,m.recount,previous)
        self.assertRaises(ValueError,m.recount,previous[1:])
        for r,c in zip(previous,self.rows,strict=True):
            r['key'] = c['key']
        self.assertRaises(ValueError,m.recount,previous)
        self.assertRaises(ValueError,m.recount,previous[::-1])


if __name__=='__main__':
    unittest.main()
