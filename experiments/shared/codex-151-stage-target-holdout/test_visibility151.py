from copy import deepcopy
import json
from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[2]/'scripts'))
import vla_diag_sampled_visibility as gate


def fixture():
    base = json.loads((HERE.parent/'codex-148-target-pair-gate'/'synthetic.json').read_bytes())
    x = base['training']['samples'][0]['example']
    view = dict(ordinal=1,frame=5,camera='front',example=gate.digest(x),active=True,area=64,
                pixels={'apple':3,'cup':7},sensor=gate.digest('raw'),policy_input=gate.digest('raw'))
    return dict(schema=gate.VERSION,contrast=base,positions=[[0,3],[0,5],[0,7]],views=[view])


def result(x):
    return gate.audit(x,gate.digest(x))


class SampledView(unittest.TestCase):
    def test_active_inputs(self):
        x = fixture()
        x['views'].append(dict(x['views'][0],camera='wrist'))
        v = result(x)
        self.assertEqual((v['stage_eligible'],v['visible_pairs'],v['witnessed_positions']),(1,1,1))
        self.assertEqual(v['pairs']['target-switch']['training_starts_with_both'],1)
        self.assertFalse(v['recognition_claim_allowed'])
        self.assertEqual(v['model_scores'],0)

    def test_fail_closed(self):
        for patch in (dict(ordinal=4),dict(ordinal=0),dict(ordinal=True),dict(frame=4),dict(active=1),
                      dict(policy_input=gate.digest('changed')),dict(area=2),dict(example=gate.digest('other')),
                      dict(pixels={'cup':-1}),dict(pixels={'cup':True}),dict(debug=True)):
            with self.subTest(patch=patch):
                x = fixture()
                x['views'][0].update(patch)
                self.assertRaises(ValueError,result,x)
        x = fixture()
        x['views'] *= 2
        self.assertRaises(ValueError,result,x)
        x = fixture()
        x['positions'].pop()
        self.assertRaises(ValueError,result,x)

    def test_seen_is_not_inferred_from_metadata(self):
        for patch in (dict(active=False),dict(pixels={'apple':9}),dict(pixels={'cup':10}),dict(pixels={})):
            x = fixture()
            x['views'][0].update(patch)
            self.assertEqual(result(x)['pairs']['target-switch']['status'],'visibility_unverified')
        x = fixture()
        x['views'].clear()
        self.assertEqual(result(x)['visible_pairs'],0)

    def test_new_condition_or_incomplete_scope(self):
        x = fixture()
        before = gate.digest(x)
        x['contrast']['training']['complete'] = False
        self.assertRaises(ValueError,gate.audit,x,before)
        self.assertEqual(result(x)['pairs']['target-switch']['status'],'unknown')
        x = fixture()
        for row in x['contrast']['requests']:
            row['layout'] = 'new'
        self.assertEqual(result(x)['visible_pairs'],0)
        x = fixture()
        tr = x['contrast']['training']
        sample = deepcopy(tr['samples'][0]); sample.update(count=1)
        sample['example'].update(target='cup',template='push')
        tr['samples'].append(sample)
        tr['expected'] += 1
        x['positions'].append([1,6])
        self.assertEqual(result(x)['pairs']['target-switch']['status'],'candidate_was_supervised')


if __name__=='__main__':
    unittest.main()
