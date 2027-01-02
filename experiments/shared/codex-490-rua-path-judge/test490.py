"""Rolling judge arithmetic, portable stream example, protocol negatives and native alignment."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE),str(HERE.parents[2]/'scripts')]
import adapter490
import vla_diag_rua_path_judge as j

KIT = '828be889521ca2d8c95e752f9c7f889347fdfaeb0ac75bbabcd6cd1a3927ad63'
ACTOR = 'de13993feeb9755b698b354b097f28d36e790dfb44e9b7c0430714c7116c99c1'
SEAL = 'c2619ae121c290e9d6ba67c894a38e46e23237a70180b5dfbc29a3ca5331d763'
EXAMPLE = 'ccfbe87a7362826492725b8ef0f5f1925f331ca028bb2125b44228a0820da6f8'
REPORT = 'f5d8379d8a3d12d98dac41ea42485008c341dd3cb8952b73423ebe24f225b30b'


class Stream(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.kit,cls.index = j.build()
        cls.example = j.example()
        cls.rows = cls.example['judges']
        cls.answers = [adapter490.answer(q) for q in cls.kit['paths']]
        cls.ledger = dict(schema=j.SCHEMA+'-answers',judge_sha256=ACTOR,kit_sha256=KIT,answers=cls.answers)

    def test_hashes(self):
        self.assertEqual(j.stamp(self.kit),KIT)
        self.assertEqual(j.stamp(self.example),EXAMPLE)
        self.assertEqual(j.stamp(self.ledger),SEAL)
        result = j.score(self.ledger,ACTOR,SEAL)
        self.assertEqual(j.stamp(result),REPORT)
        self.assertEqual(result['judges']['submitted'],self.rows['reference'])
        self.assertEqual(j.evaluate(self.answers[::-1],self.index),self.rows['reference'])
        self.assertFalse(result['certified'] or result['example'] or result['policy_trials'])

    def test_counts(self):
        r = self.rows['reference']
        self.assertEqual([k for k,m in self.rows.items() if m['matches_fixtures']],['reference'])
        self.assertEqual(r['all']['followup_available'],5)
        self.assertEqual(r['all']['strict']['windows'],14*511)
        self.assertEqual(r['all']['bystander']['windows'],9*511)
        self.assertIsNone(r['strata']['plates']['bystander'])
        self.assertEqual(self.rows['original_goal']['all']['strict']['terminal_fn'],10)

    def test_release(self):
        r = self.rows['last_frame']['all']['strict']
        self.assertEqual((r['false_positive'],r['terminal_fp'],r['terminal_fn']),(90,0,0))
        self.assertEqual(r['first']['early'],10)
        s = self.rows['relaxed_as_strict']['strata']['oven_final']['strict']
        self.assertEqual((s['false_positive'],s['terminal_fp'],s['first']['early']),(51,0,5))
        self.assertEqual(self.rows['relaxed_as_strict']['all']['followup_disagreements'],5)

    def test_disjoint(self):
        r = self.rows['separate_certificates']
        wrong, = [row for row in r['paths'] if not row['exact']]
        self.assertEqual(wrong['program'],'oven2-dev')
        self.assertEqual(wrong['strict']['first_class'],'spurious')
        self.assertEqual((wrong['strict']['first_error'],wrong['relaxed']['first_error']),(506,495))
        self.assertEqual((wrong['strict']['false_positive'],wrong['relaxed']['false_positive']),(15,26))

    def test_bystander(self):
        r = self.rows['touch_only_tilt']
        self.assertEqual(r['all']['bystander']['false_negative'],805)
        self.assertEqual(r['all']['bystander']['terminal_fn'],3)
        self.assertEqual(r['all']['strict'],self.rows['reference']['all']['strict'])
        self.assertEqual(r['all']['relaxed'],self.rows['reference']['all']['relaxed'])

    def test_online(self):
        judge = adapter490.Judge('current',['a','b'],['b','c'],True)
        def step(a=True,b=True,receiver=False,other=False,tilted=False):
            return judge.observe(dict(a=a,b=b,c=False),receiver,other,tilted,False)
        for _ in range(9):
            self.assertIsNone(step())
        self.assertEqual(step(receiver=True),(False,True,False))
        for _ in range(9):
            self.assertEqual(step(tilted=True),(False,True,False))
        self.assertEqual(step(tilted=True),(True,True,True))
        self.assertEqual(step(other=True),(False,False,False))
        self.assertEqual(step(a=False),(False,False,False))

    def test_follow_boundaries(self):
        self.assertTrue(j.follow('0'*490+'1'*21))
        self.assertIsNone(j.follow('0'*491+'1'*20))
        self.assertIsNone(j.follow('0'*511))
        self.assertFalse(j.follow('0'*490+'1'*20+'0'))
        self.assertTrue(j.follow('1'*21+'0'*490))

    def test_identity(self):
        for v in ('','a'*64):
            self.assertRaises(ValueError,j.score,self.ledger,v,SEAL)
            self.assertRaises(ValueError,j.score,self.ledger,ACTOR,v)
        for name in ('schema','judge_sha256','kit_sha256','unknown'):
            bad = dict(self.ledger,**{name:'f'*64})
            self.assertRaises(ValueError,j.score,bad,ACTOR,j.stamp(bad))

    def test_shape(self):
        for val in (None,True,'0'*510,'1'*512,'2'*511,'1'*510+'\n'):
            bad = deepcopy(self.answers)
            bad[1]['strict'] = val
            self.assertRaises(ValueError,j.evaluate,bad,self.index)
        for present in (True,False):
            bad = deepcopy(self.answers)
            row = next(a for a in bad if (a['bystander'] is not None)==present)
            row['bystander'] = None if present else '0'*511
            self.assertRaises(ValueError,j.evaluate,bad,self.index)

    def test_missing_foreign_and_duplicate(self):
        self.assertRaises(ValueError,j.evaluate,self.answers[:-1],self.index)
        for replacement in (self.answers[1],dict(self.answers[0],extra=True),dict(self.answers[0],id='a'*64)):
            self.assertRaises(ValueError,j.evaluate,[replacement]+self.answers[1:],self.index)
        with TemporaryDirectory() as d:
            path = Path(d)/'q'
            path.write_text('{"outer":{"inner":1,"inner":1}}')
            self.assertRaises(ValueError,j.read,path)
            self.assertRaises(FileExistsError,j.write,path,self.kit)

    def test_valid_mistake(self):
        bad = deepcopy(self.answers)
        bad[0]['strict'] = '1'+bad[0]['strict'][1:]
        r = j.evaluate(bad,self.index)
        self.assertEqual(r['all']['strict_without_relaxed'],1)
        self.assertEqual(r['all']['strict']['false_positive'],1)
        self.assertFalse(r['matches_fixtures'])


if __name__=='__main__':
    unittest.main()
