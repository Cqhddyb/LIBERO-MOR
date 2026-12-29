import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import card259 as c
import vla_diag_rua_handback as h


class TestHandback(unittest.TestCase):
    def setUp(self):
        self.plan, self.log = c.fixture()
        self.pin = self.log['plan']

    def evaluate(self):
        return h.grade(self.plan, self.log, self.pin)

    def test_recount(self):
        result = c.card()
        self.assertEqual(h.pin(result), h.pin(h.read(c.HERE/'card.json')))
        for name, due, early, last in [('pilot', 108, 100, 8), ('transfer', 432, 400, 32)]:
            for mode in ('serial', 'fleet'):
                r = result['observed'][name]['modes'][mode]
                self.assertFalse(r['identity_checked'])
                self.assertEqual((r['due'], r['with_budget_left'], r['terminal']), (due, early, last))
                self.assertEqual(r['exactly_once'], due)

    def test_count_and_timestamps_do_not_prove_identity(self):
        traces = c.controls()
        for name in ('clean', 'swap_same_tick', 'replace_one', 'stale', 'one_tick_late', 'one_tick_early'):
            m = traces[name]['keyed']
            self.assertEqual(m['due'], m['notices'])
            self.assertEqual(m['clean_complete'], name == 'clean')
            self.assertIsNone(m['task_score'])
        self.assertEqual(traces['swap_same_tick']['ticks_only_exact'], 6)
        self.assertEqual(traces['swap_same_tick']['keyed']['counts']['misbound'], 2)
        bad = traces['replace_one']['keyed']['counts']
        self.assertEqual((bad['missing'],bad['duplicate']), (1,1))
        self.assertEqual(traces['stale']['keyed']['unknown_notices'], 1)
        self.assertEqual(traces['one_tick_late']['keyed']['counts']['late'], 1)
        self.assertEqual(traces['one_tick_early']['keyed']['counts']['early'], 1)

    def test_truncated_is_not_lost_and_not_perfect(self):
        report = c.controls()['cut']['keyed']
        self.assertEqual((report['scheduled'],report['issued'],report['due'],report['on_time']), (6,5,4,4))
        self.assertEqual(report['counts']['missing'], 0)
        self.assertIsNone(report['clean_complete'])
        self.log['coverage'][0].update(through=4, issued=['left-0','left-2'])
        del self.log['returns'][1:3]
        self.assertEqual(self.evaluate()['counts']['missing'], 1)

    def test_returns_with_no_matching_grant(self):
        self.log['coverage'][0]['issued'] = []
        self.assertEqual(self.evaluate()['unissued_notices'], 3)
        self.log['coverage'][1]['issued'] = []
        self.assertIsNone(self.evaluate()['rate_among_due'])
        self.assertIsNone(self.evaluate()['clean_complete'])

    def test_direct_only(self):
        for ep, obs in zip(self.plan['episodes'],self.log['coverage'],strict=True):
            ep['grants'] = obs['issued'] = []
        self.log['returns'] = []
        self.pin = self.log['plan'] = h.freeze(self.plan)
        self.assertEqual(self.evaluate()['due'], 0)
        self.assertIsNone(self.evaluate()['clean_complete'])

    def test_tail_and_reordered_callbacks(self):
        self.log['returns'].reverse()
        card = self.evaluate()
        self.assertEqual((card['counts']['on_time_with_budget'],card['counts']['on_time_terminal']), (4,2))
        self.log['returns'][0]['slot'] = 0
        self.assertEqual(self.evaluate()['counts']['misbound'], 1)

    def test_unexpected_extra_notice(self):
        self.log['returns'].append(dict(self.log['returns'][0], grant='orphan'))
        self.assertEqual(self.evaluate()['rate_among_due'], 1)
        self.assertFalse(self.evaluate()['clean_complete'])

    def test_exact_deadlines(self):
        row = h.tick_coverage([2,4,6], [2,2,3], 6, 4)
        self.assertEqual((row['exactly_once'],row['extra_notices'],row['off_schedule'],row['missing'],
                          row['not_yet_due']), (0,1,1,1,1))
        for due, seen in [([2,2],[]),([True],[]),([2],[3]),([1],[True])]:
            self.assertRaises(ValueError, h.tick_coverage, due, seen, 6, 2)

    def test_scope_and_coverage(self):
        for change in ('reuse', 'overlap', 'scope', 'budget', 'future', 'count', 'bool', 'out_of_order'):
            with self.subTest(change=change):
                p, m = c.fixture()
                first = p['episodes'][0]['grants'][0]
                if change == 'reuse': first['grant'] = 'right-0'
                if change == 'overlap': first['due'] = 3
                if change == 'scope': m['coverage'][1]['episode'] = 'left'
                if change == 'budget': p['episodes'][1]['budget'] = 5
                if change == 'future': m['returns'][0]['tick'] = 7
                if change == 'count': m['coverage'].pop()
                if change == 'bool': m['returns'][0]['slot'] = False
                if change == 'out_of_order': m['coverage'][0]['issued'].reverse()
                with self.assertRaises(ValueError):
                    m['plan'] = h.freeze(p)
                    h.grade(p, m, m['plan'])
        self.plan['episodes'][0]['slot'] = 2
        self.log['plan'] = h.freeze(self.plan)
        self.assertRaises(ValueError, self.evaluate)

    def test_cli(self):
        with tempfile.TemporaryDirectory() as root:
            a, b = (Path(root)/n for n in ('plan.json','ledger.json'))
            a.write_text(json.dumps(self.plan)); b.write_text(json.dumps(self.log))
            args = [sys.executable, '-I', '-S', '-B', h.__file__]
            commitment = subprocess.check_output(args + ['freeze',a]).decode().strip()
            self.assertEqual(json.loads(subprocess.check_output(args + ['grade',a,b,'--pin',commitment])),self.evaluate())
            a.write_text('{"a":1,"a":2}')
            self.assertRaisesRegex(ValueError, 'duplicate',h.read,a)


if __name__ == '__main__':
    unittest.main()
