from pathlib import Path
import sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parent))
import exam290 as x
from exam290 import api


class TestDesign(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows=x.frames.panel('dev')[1]

    def test_stale_control(self):
        requests,look = api.design(self.rows)
        self.assertEqual(len(requests),80)
        self.assertEqual(len(look),96)
        for menu in api.MENUS:
            for g in api.GOALS:
                keys = [look[0,g,k,menu,'reset'] for k in api.GOALS]
                self.assertEqual(*keys)
                self.assertNotEqual(*[look[0,g,k,menu,'fresh'] for k in api.GOALS])

    def test_stimulus(self):
        requests,_ = api.design(self.rows)
        self.assertEqual({q['text'] for q in requests},
                         {api.prompt(r['instruction'],m) for r,_,_ in self.rows for m in api.MENUS})
        self.assertEqual(len(set(q['text'] for q in requests)),4)
        for q in requests:
            self.assertNotRegex(q['text'],r'\d{2}|tick|slot|seed|ap-br|ar-bp|early|late|swap|reset|fresh')
            _,text,_ = x.e.prior.worker.unpack(x.e.prior.worker.wire(q['text'],bytes(2*api.v.SIZE)))
            self.assertEqual(text,q['text'])

    def test_duplicate_placement(self):
        with self.assertRaises(ValueError):
            api.design(self.rows[:1]*2)
        with self.assertRaises(ValueError):
            api.design(self.rows*2)

    def test_menu(self):
        self.assertEqual(api.decode('forward','A'),api.decode('reversed','D'))
        self.assertEqual(api.decode('forward','B'),'misplaced')
        self.assertEqual(api.decode('reversed','INVALID'),'invalid')
        with self.assertRaises(ValueError):
            api.decode('forward','')
