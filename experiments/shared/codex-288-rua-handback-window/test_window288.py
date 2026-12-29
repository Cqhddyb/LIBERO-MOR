from pathlib import Path
import sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parent))
import audit288 as a
from audit288 import h


class TestWindow(unittest.TestCase):
    def setUp(self):
        self.goal = 'ap-br'
        self.s = dict(fingers={str(i):'0'*560 for i in range(5)},
                      atoms={'ap':'3'*560,'ar':'0'*560,'bp':'0'*560,'br':'0'*560})

    def check(self):
        return h.diagnose(self.goal,self.goal,dict.fromkeys(h.p.GOALS,self.s))

    def test_boundary(self):
        self.assertEqual(self.check()['outcome'],'second_missing')
        self.s['fingers']['1']='0'*269+'1'+'0'*290
        self.assertEqual(self.check()['at_return'],'ready')
        self.s['fingers']['1']='0'*270+'1'+'0'*289
        self.assertEqual(self.check()['at_return'],'unconfirmed')
        self.s['fingers']['1']='0'*279+'1'+'0'*280
        self.assertEqual(self.check()['at_return'],'unconfirmed')
        self.s['fingers']['1']='0'*280+'1'+'0'*279
        self.assertEqual(self.check()['at_return'],'ready')

    def test_alternative(self):
        self.s['atoms']['ar']='1'*280+'0'*280
        self.assertEqual(self.check()['at_return'],'ambiguous')
        self.s['atoms']['ap']='2'*280+'1'*280
        self.assertEqual(self.check()['outcome'],'wrong_bin')
        self.s['atoms']['br']='0'*550+'1'*10
        self.assertEqual(self.check()['outcome'],'strict')
        self.assertEqual(self.check()['at_return'],'wrong_bin')

    def test_contact(self):
        self.s['fingers']['4']='0'*559+'1'
        self.assertEqual(self.check()['outcome'],'first_or_contact_late')
        self.s['fingers']['4']='0'*559
        with self.assertRaises(ValueError):
            self.check()

    def test_invalid(self):
        self.s['atoms']['br']='1'*560
        row = h.diagnose(self.goal,None,dict.fromkeys(h.p.GOALS,self.s))
        self.assertTrue(row['same_start_alternative'])
        self.assertIsNone(row['first_at_end'])
        with self.assertRaises(ValueError):
            h.diagnose(self.goal,None,{self.goal:self.s})

    def test_paired(self):
        rows = [dict(r,prefix=r['commands']) for r in a.source()]
        self.assertEqual(a.compare(rows)['transfer']['pairs'],292)
        rows[1],rows[0] = rows[:2]
        with self.assertRaises(ValueError):
            a.compare(rows)
