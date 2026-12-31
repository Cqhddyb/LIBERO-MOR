"""No simulator calls or private inputs."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import gate339 as gate
from gate339 import pin, first_grasp, passed


class TrainingOnly(unittest.TestCase):
    def test_crossovers_blocked(self):
        jobs = gate.contract()['jobs']
        self.assertEqual([j['id'] for j in jobs],['140p','140r','240p','240r'])
        self.assertEqual(len({j['key'] for j in jobs}),4)
        import read_hold339 as earlier
        used = earlier.tickets()+earlier.clean.tickets()+earlier.old.tickets()
        self.assertFalse(set(j['key'] for j in used)&set(j['key'] for j in jobs))
        for j in jobs:
            self.assertEqual(j['id'][0],j['bank'])
            self.assertEqual(j['arm'],'direct')
            self.assertEqual(j['registration']['instruction'],gate.motor.design()['requests'][j['id']]['instruction'])
        with self.assertRaises(ValueError):
            gate.check_start('130p',{})
        with self.assertRaises(ValueError):
            gate.verify({},pin({}))

    def test_fixed_training_inputs(self):
        for k in ['140','240']:
            original = gate.q.frozen()['starts'][k]
            gate.check_start(k+'p',original)
            with self.assertRaises(ValueError):
                gate.check_start(k+'r',original)
            changed = deepcopy(original)
            changed['packet'] = pin('second')
            gate.check_start(k+'r',changed)
            for v in changed['captures']:
                v['agentview']['rgb']=pin('substitute')
            with self.assertRaises(ValueError):
                gate.check_start(k+'r',changed)

    def test_no_tie_credit(self):
        def sequence(text):
            return text.ljust(280,'0')
        def outcome(a,b):
            return first_grasp(dict(a=sequence(a),b=sequence(b)),'a')
        self.assertEqual(outcome('0777','7777'),dict(tick=3,bodies=['b'],correct=False))
        self.assertEqual(outcome('777','777'),dict(tick=3,bodies=['a','b'],correct=False))
        self.assertTrue(outcome('5777','677')['correct'])
        self.assertIsNone(outcome('77477','56565')['tick'])
        with self.assertRaises(ValueError):
            first_grasp(dict(a='777'),'a')

    def test_gate(self):
        good = dict(strict=True,supported=True,tolerant=True,first_grasp=dict(correct=True))
        self.assertTrue(passed(good))
        for k in good:
            for val in (None,False,1):
                miss = deepcopy(good)
                if k=='first_grasp': miss[k]['correct'] = val
                else: miss[k] = val
                self.assertFalse(passed(miss))
