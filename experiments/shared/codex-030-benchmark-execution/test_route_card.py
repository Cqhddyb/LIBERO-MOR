"""Synthetic changes to a verified fixture; these do not count as new runs."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[3]/'scripts'))
import vla_diag_route as routes


def synthetic():
    doc = routes.reference()
    doc.pop('summary')
    doc['track'] = routes.DUAL
    for p in doc['pairs'].values():
        for k in ('online','opposite'):
            p[k].update(same_device=False, split_attested=True)
    return doc


class Routes(unittest.TestCase):
    def test_028(self):
        r = routes.card(routes.reference())
        self.assertEqual((r['physical_branches'],r['control_calls'],r['shadow_calls']), (24,12,132))
        self.assertEqual(r['online']['spatial']['switch_rescues_wrong'], routes.fraction(3,3))
        self.assertEqual(r['online']['spatial']['correct_but_failed'], 1)
        self.assertEqual(r['online']['grip']['both_fail'], 3)
        self.assertEqual(r['paired_queries']['grip_truth_changed']['changed'],routes.fraction(0,6))
        self.assertFalse(any(r['development_signal'].values()))

    def test_truth_and_rejections(self):
        p,s = routes.TOOLS
        groups = [(p,p,p,p), (p,s,p,s), (s,p,p,s), ('REJECT',s,p,s), (s,p,None,p)]
        self.assertEqual(routes.changes(groups),dict(candidates=5,eligible=3,rejected=1,
            changed=routes.fraction(2,3),both_correct=routes.fraction(1,3)))
        self.assertIsNone(routes.changes([groups[0]])['changed']['rate'])

    def test_rejected_tool_not_wrong_choice(self):
        d = synthetic()
        pair = next(p for key,p in d['pairs'].items() if 'goal_03' in key and key.endswith('clean'))
        c = pair['calls'][0]
        c.update(answer='REJECT',reply_sha=routes.sha(b'abstain'))
        r = routes.card(d)['online']['grip']
        self.assertEqual(r['fallback'],1)
        self.assertEqual(sum(v for k,v in r['choice_by_online_opposite'].items() if k.startswith('rejected:')),1)

    def test_swap_order_and_one_correction(self):
        d = synthetic()
        old = routes.card(d)
        k = next(key for key,r in old['sites'].items() if r['family']=='spatial' and r['choice']=='wrong')
        p = d['pairs'][k]
        ans = p['opposite']['skill']
        p['calls'][0].update(answer=ans, reply_sha=routes.sha(ans.encode()))
        with self.assertRaises(ValueError):
            routes.card(d)
        p['opposite'],p['online'] = p['online'],p['opposite']
        d['workers']['vlm']['revision'] = 'a'*40
        delta = routes.contrast(old,routes.card(d))['spatial']
        self.assertEqual((delta['corrected'],delta['strict_gain'],delta['strict_loss']), (1,1,0))
        with self.assertRaises(ValueError):
            routes.contrast(routes.card(routes.reference()),routes.card(d))

    def test_reject_drift(self):
        for field,value in [('split_attested', False), ('same_device',True), ('cpu_exact',False), ('prefix','a'*64)]:
            d = synthetic()
            next(iter(d['pairs'].values()))['opposite'][field] = value
            with self.assertRaises(ValueError):
                routes.card(d)
        d = synthetic()
        next(iter(d['pairs'].values()))['calls'][1]['input_sha'] = 'b'*64
        with self.assertRaises(ValueError):
            routes.card(d)
        with self.assertRaises(ValueError):
            routes.card(dict(synthetic(), formal_n=1))


if __name__ == '__main__':
    unittest.main()
