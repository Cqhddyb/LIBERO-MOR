"""Artificial evidence only. A realistic layout of 64 branches, never a real query or a new physical run."""
import copy
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import score476 as score
from score476 import q, card, digest, bank, HERE, read, task
from queries476 import sha
from test475 import trace


def fixture():
    plan = read(HERE/'plan.json')
    groups = bank.original()
    rows, frames = [], {}
    for job in plan['jobs']:
        i,j,lost = job['index'],job['role'],job['lost']
        spec = groups[i]['screens'][0]
        state = (i,j,lost)
        raw = [bytes([n])*q.src.wire.SIZE for n in [i*4+j,64+i*4+j+int(lost==9)*64,220+j]]
        frames.update({sha(b):b for b in raw})
        m = dict(states=digest(job),raw=digest(job),key=job['key'],start=job['start'],signals=trace(),
                 commands=job['proof']['delivered'],sim_us=14000000)
        rows.append(dict(motion=m,wall_ns=20,replayed=digest(m),replay_ns=30,views=list(map(sha,raw)),
                         prefix_states=digest(state),camera_ns=12,screen=digest(spec)))
    return plan,groups,dict(plan=digest(plan),units=rows),frames


class Support(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = fixture()

    def test_shape_and_history(self):
        plan,groups,doc,frames = self.data
        cfg,jobs = q.prepare(plan,groups,doc,frames)
        self.assertEqual(len(cfg['registration']),64)
        self.assertEqual(len(set(a['header'] for a in jobs)),64)
        self.assertTrue(all(j['images'] == doc['units'][2*j['pair']]['views'] for j in jobs))
        for job in jobs:
            self.assertNotIn('t=146',job['text'])
            self.assertLess(len(job['text']),2048)
        self.assertEqual(len(bank.keys(plan)),193)

    def test_splice(self):
        p,g,d,f = self.data
        for key in ('prefix_states','views','motion'):
            d1 = dict(d,units=[d['units'][0],dict(d['units'][1]),*d['units'][2:]])
            d1['units'][1][key] = d['units'][2][key]
            with self.assertRaises(ValueError):
                bank.support(p,g,d1)
        with self.assertRaises(ValueError):
            bank.support(p,g,dict(d,units=d['units'][:-1]))

    def test_aliased_or_wrong_tape(self):
        p,g,_,_ = self.data
        for k in ('key','proof','patch'):
            altered = copy.deepcopy(p)
            altered['jobs'][1][k] = altered['jobs'][0][k]
            with self.assertRaises(ValueError):
                bank.validate(altered,g)

    def test_missing_words(self):
        with self.assertRaises(ValueError):
            score.evaluate([], {})

    def test_opposite_choices_at_equal_score(self):
        cases,answers = [],{}
        for i in (1,6,8,15):
            for j in range(4):
                for dose in (2,9):
                    k = len(cases)
                    for positive in (False,True):
                        answers[k,positive] = dict(value=True,ns=100,wait_ns=1000)
                    grades = [dict(strict=ok,tolerant=ok,nominal20=True) for ok in (dose==2,dose==9)]
                    cases.append(dict(start=i,role=j,lost=dose,progress=dict(reached=dose==2,um=80000),
                                      branches=grades,physical_difference=True))
        r,_ = score.evaluate(cases,answers)
        self.assertEqual(r['wording_action_flips'],32)
        for name in score.POLARITY.values():
            self.assertEqual(r['results'][name]['strict']['chosen'],16)
            self.assertEqual(r['results'][name]['strict']['measured_threshold'],32)
            self.assertEqual(r['results'][name]['instructions']['all_strict'],0)
        self.assertEqual(r['results']['less_than']['strict']['rescue'],16)
        self.assertEqual(r['results']['less_than']['strict']['harm'],16)
        answers[0,True]['ns'] = 1001
        with self.assertRaises(ValueError):
            score.evaluate(cases,answers)
        del answers[0,True]
        with self.assertRaises(ValueError):
            score.evaluate(cases,answers)

    def test_missing_pixels(self):
        p,g,d,f = self.data
        first = q.ordered(p,d)[0]
        mixed = dict(f)
        mixed[first['images'][0]] = b''
        with self.assertRaises(ValueError):
            q.packet(first,mixed)


if __name__ == '__main__':
    unittest.main()
