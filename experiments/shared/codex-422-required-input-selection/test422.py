from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import sensitivity422 as a


class TestProfile(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data,cls.flags = a.inputs(True)

    def test_nonlanguage_excluded_before_calibration(self):
        e,p,s,t = self.data
        x = a.choice.analyze(e,p,s,t,language=self.flags)
        y = a.choice.analyze(e,p,s,t)
        self.assertNotIn('intact_zero',x['panels']['C4b_wrist_blackout']['candidates'])
        self.assertIn('intact_zero',y['panels']['C4b_wrist_blackout']['candidates'])
        for name,table in x['panels'].items():
            self.assertEqual(table['nc'],y['panels'][name]['nc'])
            for fold in table['task']['folds']:
                for k in a.choice.RULES:
                    self.assertNotIn('intact_zero',fold[k]['chosen'])

    def test_bad_declaration_or_duplicate_receipt(self):
        for bad in (dict(self.flags,pi05=1),dict(self.flags,pi05=None),{},dict(self.flags,fake=True)):
            with self.assertRaises(ValueError):
                a.choice.analyze(*self.data,language=bad)
        e,p,s,t = self.data
        with self.assertRaises(ValueError):
            a.choice.analyze(e,p,dict(s,pi05=s['cogact']),t,language=self.flags)

    def test_no_competition(self):
        x = a.choice.analyze(*self.data,language={m:m=='pi05' for m in self.flags})
        for report in x['panels'].values():
            self.assertEqual(report['status'],'insufficient_candidates')
            self.assertIsNone(report['task'])

    def test_delete_and_refit(self):
        present = a.choice.analyze(*self.data,language=self.flags)['panels']['Pace']
        absent = a.omit(self.data,self.flags,'pi05')['panels']['Pace']
        self.assertEqual(present['scheduled'],absent['scheduled'])
        for fold in absent['task']['folds']:
            self.assertNotIn('pi05',fold['condition']['chosen'])
        with self.assertRaises(ValueError):
            a.omit(self.data,self.flags,'intact_zero')
        with self.assertRaises(ValueError):
            a.sensitivity(present,{k:deepcopy(present) for k in present['candidates']})

    def test_signed_exact_tails(self):
        x = a.extrema(dict(a='3/2',b='-2/5',c='-2/5',d=0))
        self.assertEqual((x['positive'],x['zero'],x['negative']),(1,1,2))
        self.assertEqual(x['min_when_missing'],['b','c'])


if __name__=='__main__':
    unittest.main()
