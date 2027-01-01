from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[2]/'scripts'))
import vla_diag_policy_selection as c


class PolicyChoice(unittest.TestCase):
    def setUp(self):
        self.suites = {'a':'I','b':'I','c':'II','d':'II'}
        self.clean = {'x':dict(a=0,b=0,c=1,d=0),'y':dict(a=1,b=1,c=0,d=0)}
        self.match = {'x':dict(a=0,c=1),'y':dict(a=1,c=0)}
        self.target = {'x':dict(a=1,c=1),'y':dict(a=0,c=1)}

    def score(self):
        return c.panel(self.suites,dict.fromkeys(self.suites,1),dict(a=1,c=1),self.clean,self.match,self.target)

    def test_no_held_clean_or_stress_leak(self):
        first = self.score()['task']['folds'][0]
        self.clean['x']['a'] = self.match['x']['a'] = 1
        self.target['x']['a'] = 0
        second = self.score()['task']['folds'][0]
        for k in c.RULES:
            self.assertEqual(first[k]['chosen'],second[k]['chosen'])
            self.assertEqual(first[k]['best'],second[k]['best'])
        self.assertNotEqual(first['condition']['expected'],second['condition']['expected'])

    def test_hold_clean_only_member_of_family(self):
        fold = self.score()['suite']['folds'][0]
        self.assertEqual(fold['global_clean']['calibration_n'],2)
        self.assertEqual(fold['global_clean']['chosen'],['x'])
        self.assertEqual(fold['matched']['calibration_n'],1)
        self.suites['c']='I'
        self.assertEqual(self.score()['suite'],dict(status='no_calibration_support',folds=None))

    def test_tie_no_oracle(self):
        self.assertEqual(self.score()['task']['totals']['condition'],
                         dict(expected='3/2',rate='3/4',min=1,max=2,tied_folds=1))
        self.target = dict(reversed(self.target.items()))
        self.assertEqual(self.score()['task']['folds'][0]['condition']['expected'],'1/2')
        a = {'x':{'a':1,'b':1},'y':{'a':1,'b':1}}
        r = c.evaluate(a,['a'],{'a':1},{'x':{'a':4,'b':0},'y':{'a':0,'b':4}},['a','b'])
        self.assertEqual(r['expected'],'4')

    def test_nc_not_zero(self):
        self.clean['z'] = dict.fromkeys(self.suites,1)
        row = self.score()
        self.assertEqual(row['nc'],['z'])
        self.assertNotIn('z',row['task']['folds'][0]['global_clean']['chosen'])
        del self.match['y'],self.target['y']
        self.assertEqual(self.score()['status'],'insufficient_candidates')

    def test_no_hidden_missingness(self):
        eps = [dict(episode_id=str(i),probe=p,task_uid='t') for i,p in enumerate(('s0','wrist'))]
        records = [('0',False),('1',True)]
        self.assertEqual(c.project(eps,records[:1],{'wrist'}),{'s0':{'t':0}})
        for rows,nc in ((records,{'wrist'}),(records[:1],set()),(records*2,set()),
                        (records[:1]+[('1',1)],set()),(records,{'unknown'})):
            with self.assertRaises(ValueError):
                c.project(eps,rows,nc)
        del self.target['y']['a']
        with self.assertRaises(ValueError):
            self.score()

    def test_external_smoke_is_not_an_evaluation(self):
        try:
            import numpy
        except ImportError:
            self.skipTest('native verifier requires numpy')
        smoke = HERE.parent/'codex-030-benchmark-execution/smoke'
        with self.assertRaisesRegex(ValueError,'complete Core'):
            c.local([smoke,smoke.parent/'motion_smoke'])
        with self.assertRaisesRegex(ValueError,'distinct run'):
            c.local([smoke,smoke])


if __name__=='__main__':
    unittest.main()
