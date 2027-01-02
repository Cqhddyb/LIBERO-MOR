"""Artificial hand-backs; no model calls and no access to new physical outcomes."""
from copy import deepcopy
from dataclasses import asdict
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import read484 as r
from outcomes483 import End
import audit484 as independent
from test_submit483 import fixture


def synthetic():
    # All patterns repeat, but the command and state commitments are distinct.
    panel = []
    hits = [{0,2,3,6}, {0,3,8}, {0}, {1,4}, {8}, set(), set(range(9)), {2}]
    for i in range(32):
        row = []
        for d in range(9):
            hit = d in hits[i%len(hits)]
            row.append(End(hit, hit, True, 80000, 21 if hit else 10, f'command-{i}-{d}',f'state-{i}-{d}'))
        panel.append(tuple(row))
    return panel


class TestProfile(unittest.TestCase):
    def setUp(self):
        self.panel = synthetic()
        self.grid = {(i,d):asdict(e) for i,row in enumerate(self.panel) for d,e in enumerate(row)}

    def test_changing_wait(self):
        selected = {i for i in range(32) if i%3}
        choices = [i in selected for i in range(32)]
        for delta in (0,1):
            waits = [i%10*50_000_000 + delta for i in range(32)]
            out = r.profile(self.panel, choices, waits, trace=True)
            independent.check_decisions(self.grid,out,selected,waits,trace=True)
            self.assertEqual(out['would_write'],out['changed_commands'])
            self.assertEqual(out['diagnosis']['reasons']['harmful_edit'],out['strict']['harm'])
            damaged = deepcopy(out)
            damaged['diagnosis']['points'][0]['reason'] = 'guessed'
            with self.assertRaises(ValueError):
                independent.check_decisions(self.grid,damaged,selected,waits,trace=True)

    def test_every_fixed_slot(self):
        for action in (True,False):
            choices = [action]*32
            controls = r.schedule(self.panel,choices)
            self.assertEqual(set(controls), set('012345678'))
            for k,v in controls.items():
                independent.check_decisions(self.grid,v,set(range(32)) if action else set(),[int(k)*50_000_000]*32)
                diag = v['diagnosis']
                self.assertEqual(diag['lost_while_authorized']+diag['lost_after_expiry'],diag['reasons']['lost_opportunity'])
                self.assertEqual(sum(diag['reasons'].values()),32)
            self.assertEqual(controls['8']['would_write'],0)

    def test_no_partial_averages(self):
        for panel in (self.panel[:-1], [self.panel[0][1:]]+self.panel[1:]):
            with self.assertRaises(ValueError):
                r.profile(panel,[True]*32,[1]*32)
        with self.assertRaises(ValueError):
            r.profile(self.panel,[True]*31,[1]*32)
        bad = [True]*32
        bad[2] = 1
        with self.assertRaises(ValueError):
            r.profile(self.panel,bad,[1]*32)

    def test_bound_ledger_with_new_slot(self):
        doc = fixture(100_000_000)
        with patch.object(r,'load', return_value=(self.panel, {})):
            result = r.external(doc,doc['actor'],r.digest(doc))
            for name, pick in [('at_least',True),('less_than',False)]:
                item = result['model'][name]['observed_wait']
                self.assertEqual(item['would_write'],32 if pick else 0)
                self.assertEqual(item['strict']['hits'],sum(row[2 if pick else 8].strict for row in self.panel))
                self.assertEqual(item['missing_indices'],[])
            self.assertIsNone(result['online_score'])
            self.assertFalse(result['certified'])

    def test_wrong_order_actor_and_time(self):
        doc = fixture(350_000_001)
        with patch.object(r,'load',side_effect=AssertionError('invalid answers reached grading')):
            with self.assertRaises(ValueError):
                r.external(doc,doc['actor'],'f'*64)
            for key in ('header', 'actor', 'time', 'missing'):
                bad = deepcopy(doc)
                if key == 'header':
                    bad['answers'].reverse()
                elif key == 'actor':
                    bad['actor'] = r.age.q.ACTOR
                elif key == 'time':
                    bad['answers'][1]['wait_ns'] = True
                else:
                    bad['answers'].pop()
                with self.assertRaises(ValueError):
                    r.external(bad,bad['actor'],r.digest(bad))


if __name__ == '__main__':
    unittest.main()
