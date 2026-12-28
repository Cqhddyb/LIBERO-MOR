"""Synthetic data, no policy or robot. Exercises the same CLI available to an outside host."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[3]/'scripts'))
import vla_diag_rua_followup as f


def term(first=260,*,gap=False,strict=True,passed=True):
    follow = first is not None and first<=260
    return dict(horizon=280,strict_first=first,strict=strict,followed=follow,
                any_later_strict_loss=gap if first is not None else None,
                endpoint_strict_loss=not strict if first is not None else None,strict20=passed if follow else None)


def example():
    keys = list(map(f.digest,range(7)))
    plan = dict(schema=f.SCHEMA,ticks=280,hz=20,judge=keys[0],left=keys[1],right=keys[2],
                pairs=[dict(start=keys[3],request=keys[4],left=keys[5],right=keys[6])])
    tag = f.freeze(plan)
    def row(k,t):
        replay = f.digest([k,0])
        return dict(ticket=k,terminal=t,replay=replay,binding=f.digest([tag,k,replay,t]))
    return plan,[row(keys[5],term()),row(keys[6],term(261))]


class Timing(unittest.TestCase):
    def test_last_possible_tick(self):
        doc = f.compare([(term(),term(261))],280)
        self.assertEqual(doc['terminal']['both'],1)
        self.assertEqual(doc['opportunity_given_both_terminal']['left_only'],1)
        self.assertEqual(doc['right']['spare_ticks']['minimum'],-1)
        self.assertEqual(doc['left']['spare_ticks']['maximum'],0)
        self.assertEqual(doc['right']['hold_bounds_given_reached'],dict(lower=0,upper=1,denominator=1))
        self.assertIsNone(doc['right']['strict20_given_followed'])
        self.assertIsNone(doc['paired_strict20'])

    def test_existing_loss_narrows_upper_bound(self):
        sample = [term(280),term(263,gap=True,strict=False),term(262,gap=True),term(),
                  term(255,strict=False,gap=True),term(gap=True,passed=False),term(None,strict=False)]
        row = f.summarize(sample,280)
        self.assertEqual(row['hold_bounds_given_reached'],dict(lower=2,upper=3,denominator=6))
        self.assertEqual(row['late_with_observed_loss'],2)
        self.assertEqual(row['strict20_given_followed'],dict(n=2,d=3))
        self.assertEqual(row['lost_at_end_after_pass'],1)
        self.assertIsNone(f.summarize(sample[-1:],280)['hold_bounds_given_reached'])

    def test_opposite_directions_and_paired_deltas(self):
        yes,no = term(),term(252,gap=True,passed=False)
        doc = f.compare([(yes,no),(no,yes),(yes,term(None,strict=False))],280)
        self.assertEqual(doc['paired_strict20'],dict(n=2,both=0,neither=0,left_only=1,right_only=1))
        self.assertEqual(doc['first_tick_right_minus_left']['histogram'],{'8':1,'-8':1})
        self.assertEqual(doc['joint']['passed']['never'],1)
        self.assertEqual(doc['terminal']['left_only'],1)

    def test_inconsistent_flags_fail_closed(self):
        for bad in (term(None),term(280,gap=True),term(261,strict=False),term(260,gap=True),term(261.0),
                    term(9),term(281),term(passed=False),term(passed=None),term(gap=0),term(strict=1),
                    dict(term(261),strict20=False),dict(term(),horizon=300),dict(term(),followed=1)):
            self.assertRaises(ValueError,f.classify,bad,280)

    def test_binding_and_coverage(self):
        plan,rows = example()
        tag = f.freeze(plan)
        self.assertEqual(f.audit(plan,tag,rows[::-1]),f.audit(plan,tag,rows))
        for other in (rows[:1],rows[:1]*2,rows[:1]+[dict(rows[1],terminal=term(280))],
                      rows[:1]+[dict(rows[1],ticket=rows[0]['ticket'])]):
            self.assertRaises(ValueError,f.audit,plan,tag,other)
        self.assertRaises(ValueError,f.audit,dict(plan,hz=30),tag,rows)
        self.assertRaises(ValueError,f.freeze,dict(plan,pairs=plan['pairs']*2))
        self.assertRaises(ValueError,f.freeze,dict(plan,right=plan['left']))
        self.assertRaises(ValueError,json.loads,'{"x":0,"x":1}',object_pairs_hook=f.unique)

    def test_cli(self):
        with tempfile.TemporaryDirectory() as root:
            plan,rows = example()
            p,r = Path(root)/'plan.json',Path(root)/'receipts.json'
            p.write_text(json.dumps(plan));r.write_text(json.dumps(rows))
            cmd = [sys.executable,'-B','-I','-S',f.__file__]
            tag = subprocess.check_output([*cmd,'freeze',p]).decode().strip()
            self.assertEqual(tag,f.freeze(plan))
            data = json.loads(subprocess.check_output([*cmd,'score',p,r,'--pin',tag]))
            self.assertEqual(data,f.audit(plan,tag,rows))

            extra = json.loads(subprocess.check_output([*cmd,'score',p,r,'--pin',tag,'--after-pass']))
            self.assertNotIn('terminal_given_both_passed',data)
            self.assertIsNone(extra.pop('terminal_given_both_passed'))
            self.assertEqual(data,extra)

    def test_identical_replay_conflict(self):
        plan,rows = example()
        tag = f.freeze(plan)
        left,right = rows
        right['replay'] = left['replay']
        def bind():
            right['binding'] = f.digest([tag,right['ticket'],right['replay'],right['terminal']])
        bind()
        self.assertRaisesRegex(ValueError,'conflicting terminal',f.audit,plan,tag,rows)
        right['terminal'] = left['terminal'].copy()
        bind()
        self.assertEqual(f.audit(plan,tag,rows,after_pass=True)['terminal_given_both_passed']['both'],1)

    def test_after_pass_distinguishes_endpoint_from_short_hold(self):
        plan,rows = example()
        tag = f.freeze(plan)
        lost = term(251,gap=True,strict=False)
        for a,b,key in [(term(),term(),'both'),(term(),lost,'left_only'),(lost,term(),'right_only'),(lost,lost,'neither'),
                        (term(),term(252,gap=True,passed=False),None)]:
            for r,t in zip(rows,(a,b),strict=True):
                r.update(terminal=t,binding=f.digest([tag,r['ticket'],r['replay'],t]))
            self.assertNotEqual(rows[0]['replay'],rows[1]['replay'])
            result = f.audit(plan,tag,rows[::-1],after_pass=True)
            self.assertEqual(result,f.audit(plan,tag,rows,after_pass=True))
            cells = result['terminal_given_both_passed']
            if key is None:
                self.assertIsNone(cells)
                self.assertEqual(result['common_followed'],1)
            else:
                self.assertEqual(cells['n'],1)
                self.assertEqual(cells[key],1)
