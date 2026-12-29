"""Generated bits only. No measured decisions or simulator calls."""
from copy import deepcopy
import sys
from pathlib import Path
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / 'scripts'))
import vla_diag_rua_transfer as api
from vla_diag_rua_transfer import digest


def sample(ok):
    return dict(strict=ok, strict20=None, tolerant=ok, first_pass=False, ever_strict=ok, with_regrasp=False,
                with_light_contact=False, other_run3=False, calls=24, wall_ns=10, blocked_ns=7)


def example():
    groups, outcomes = [], {}
    for i, pair in enumerate((('soup','coffee mug'),('tea','tea pot'),('tea pot','soup'))):
        prompts = [f'put the {a} {d}' for a in pair for d in ('on the plate','in the basket')]
        starts = []
        for s in range(2):
            keys = [[digest([i,s,j,k]) for k in range(2)] for j in range(4)]
            starts.append(dict(keys=keys, input=digest([i,s])))
            for j, ks in enumerate(keys):
                for k, key in enumerate(ks):
                    # First group: right only, left only, both, neither. Background tied.
                    outcomes[key] = sample(i == 0 and (j == 2 or j + k == 1))
        groups.append(dict(layout=0, prompts=prompts, starts=starts))
    plan = dict(schema=api.VERSION, skills=[digest(0),digest(1)], parent=digest('parent'),
                routes=[dict(rooms=['source','exam'], groups=groups)])
    return plan, dict(plan=digest(plan), outcomes=outcomes)


class Transfer(unittest.TestCase):
    def setUp(self):
        self.p, self.e = example()
        self.r = self.p['routes'][0]
        self.g = self.r['groups'][0]

    def args(self):
        return self.p, digest(self.p), self.e, digest(self.e)

    def test_crossed_effect(self):
        choices = api.decisions(*self.args())
        first = choices['routes'][0]['forward'][0]
        self.assertEqual(first['n'], 6)  # both other names in one pair and only tea pot in the third
        self.assertEqual(first['source_discordant'], 2)
        self.assertEqual(first['choices'], dict(withheld=[0]*4, matched=[1,0,0,0], misbound=[0,0,1,0]))
        result = api.card(*self.args(), choices)['forward']['total']
        self.assertEqual((result['both'], result['neither'], result['one']), (1,9,2))
        control = result['policies']['matched']
        self.assertEqual(control['vs_withheld'], dict(switched=1,gain=1,loss=0,retained=2,neither=9))
        self.assertEqual(control['strict']['yes'], 3)
        self.assertEqual(control['meanings']['n'], 8)
        self.assertIsNone(control['strict20']['rate'])
        self.assertEqual(control['wall_ns'], 120)
        self.assertEqual(control['blocked_ns'], 84)

    def test_negative_transfer(self):
        x,y = self.g['starts'][1]['keys'][0]
        data = self.e['outcomes']
        data[x], data[y] = data[y], data[x]
        decisions = api.decisions(*self.args())
        out = api.card(*self.args(), decisions)['forward']['total']['policies']
        self.assertEqual(out['matched']['vs_withheld']['loss'], 1)

    def test_no_selectable_opportunities(self):
        for key in self.e['outcomes']:
            self.e['outcomes'][key] = sample(False)
        out = api.card(*self.args(), api.decisions(*self.args()))['reverse']['total']
        self.assertEqual(out['strict_ceiling']['rate'], 0)
        self.assertIsNone(out['policies']['misbound']['hit_if_one']['rate'])

    def test_no_exam_dependence(self):
        a = api.decisions(*self.args())
        for k in api.source_keys(self.r, 1):
            self.e['outcomes'][k] = sample(True)
        b = api.decisions(*self.args())
        self.assertEqual(a['routes'][0]['forward'], b['routes'][0]['forward'])
        self.assertNotEqual(a['routes'][0]['reverse'], b['routes'][0]['reverse'])
        with self.assertRaises(ValueError):
            api.decide(self.r, 0, {k:True for k in self.e['outcomes']})

    def test_learner_inputs(self):
        queries = self.g['prompts']
        bg = [[q,False,True] for q in self.r['groups'][1]['prompts']]
        data = [[q,False,False] for q in queries[:2]]
        self.assertEqual(api.select(api.fit(bg,data), queries[0]), 1)
        for rows in (data[:1], data+data, [[queries[0], 0, False], data[1]]):
            with self.assertRaises(ValueError):
                api.fit(bg, rows)
        with self.assertRaises(ValueError):
            api.fit(bg+data, data)
        for q in (dict(instruction=queries[0]), 'put the coffee mug on the plate and the soup in the basket'):
            with self.assertRaises(ValueError):
                api.parts(q)

    def test_missing_or_aliased(self):
        old = deepcopy(self.g['starts'][1])
        self.g['starts'][1] = deepcopy(self.g['starts'][0])
        with self.assertRaises(ValueError):
            api.validate_plan(self.p, digest(self.p))
        self.g['starts'][1] = old
        del self.e['outcomes'][old['keys'][1][0]]
        with self.assertRaises(ValueError):
            api.decisions(*self.args())

    def test_reordered_quartet(self):
        self.g['prompts'].reverse()
        with self.assertRaises(ValueError):
            api.validate_plan(self.p,digest(self.p))

    def test_input_order_irrelevant(self):
        a = api.decisions(*self.args())
        self.e['outcomes'] = dict(reversed(list(self.e['outcomes'].items())))
        self.assertEqual(a, api.decisions(*self.args()))

    def test_integrity(self):
        a = api.decisions(*self.args())
        a['routes'][0]['forward'][0]['choices']['withheld'][0] = False
        with self.assertRaises(ValueError):
            api.card(*self.args(), a)
        args = self.args()
        row = next(iter(self.e['outcomes'].values()))
        row['blocked_ns'] = 12
        for inputs in (args, self.args()):
            with self.assertRaises(ValueError):
                api.decisions(*inputs)
        row.update(blocked_ns=5,strict20=False)
        with self.assertRaises(ValueError):
            api.decisions(*self.args())


if __name__ == '__main__':
    unittest.main()
