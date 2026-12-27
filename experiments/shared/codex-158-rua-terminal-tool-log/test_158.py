import unittest

import exam158 as x
from exam158 import f
from vla_diag_rua_log_cross import ARMS, score


class Audit(unittest.TestCase):
    def test_material(self):
        first, tail = x.keys('pilot'), x.keys('rest')
        self.assertEqual((len(first), len(tail), len(set(first+tail))), (4, 156, 160))
        spec, texts = f.build()
        for row in spec['rows']:
            q = row['questions']
            self.assertEqual(set(q), set(ARMS))
            self.assertEqual(len({tuple(spec['inputs'][k]['rgb']) for k in q.values()}), 1)
            versions = [texts[q[a]].split('\n') for a in ARMS]
            idx = versions[0].index(f.NOTICE)+1
            self.assertEqual(len({tuple(v[:idx]+v[idx+1:]) for v in versions}), 1)
            self.assertEqual(len({v[idx] for v in versions}), 4)
            self.assertTrue(versions[0][idx].startswith('Tools requested: '+', '.join(f.tools(row['goal']))+','))
            self.assertEqual(len({v[idx].split(', ')[2] for v in versions}), 1)

    def test_invariance_is_not_correctness(self):
        report = score([(True, dict.fromkeys(ARMS, 'FAILED'))])
        self.assertEqual((report['invariant'],report['all_correct']), (1,0))
        with self.assertRaises(ValueError):
            score([(None, dict.fromkeys(ARMS, 'FAILED'))])

    def test_invalid_and_direction(self):
        r = score([(True, dict(MM='DONE', MX='INVALID', XM='FAILED', XX='DONE'))])
        flip = r['matched_to_crossed']['package']
        self.assertIsNone(flip['MX->XX']['changed_if_legal']['rate'])
        self.assertEqual(flip['MM->XM']['losses'], 1)
        self.assertEqual(flip['MX->XX']['gains'], 1)
        self.assertEqual(r['any_invalid'], 1)

    def test_wrong_log(self):
        with self.assertRaises(ValueError):
            f.change('wrong', ['PUDDING','PLATE','RETRY'], 'ap', 'MM')
        with self.assertRaises(ValueError):
            x.verify('pilot', {})
