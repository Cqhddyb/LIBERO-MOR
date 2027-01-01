from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import probe469 as demo
from vla_diag_rua_action_origin import audit, pin, instrument, plan, host


class Origin(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.frozen, cls.ev = demo.fixture_run('direct')
        cls.card = audit(cls.frozen, pin(cls.frozen), cls.ev, pin(cls.ev))

    def rejected(self, evt):
        with self.assertRaises(ValueError):
            audit(self.frozen, pin(self.frozen), evt, pin(evt))

    def test_separate_denominators(self):
        x = self.card
        self.assertEqual([x['unique'][k]['total'] for k in ('choice', 'brain', 'motor')], [102]*3)
        self.assertEqual([x[k]['total'] for k in ('delivered', 'unused')], [280, 140])
        self.assertEqual([x[k]['fallback'] for k in ('delivered', 'unused')], [3, 2])
        self.assertEqual([x['arms'][k]['writes']['fallback'] for k in host.ARMS], [0, 0, 0, 1])
        self.assertEqual([x['arms'][k]['routing']['total'] for k in host.ARMS], [0, 0, 18, 35])
        self.assertEqual(x['reclaims'], dict(total=17, policy=16, fallback=1, unknown=0))
        self.assertEqual(x['details'][0]['tick'], 8)
        self.assertIsNone(x['score'])
        self.assertIsNone(x['pace'])

    def test_same_trace_different_origins(self):
        x = demo.exercise()
        self.assertEqual(x, json.loads((HERE/'results.json').read_bytes()))
        b = x['cases']
        self.assertEqual(b['skill']['calls']['motor']['fallback'], 1)
        self.assertEqual(sum(r['fallback'] for r in b['skill']['writes'].values()), 3)
        self.assertEqual(b['choice']['first_reclaim']['decision'], 'fallback')
        self.assertEqual(b['choice']['first_reclaim']['motion'], 'policy')
        self.assertEqual(b['choice']['delivered']['fallback'], 0)
        self.assertEqual(b['unused']['reclaims']['policy'], 17)
        self.assertEqual(b['unused']['unused']['fallback'], 1)
        self.assertEqual(b['blind']['reclaims']['unknown'], 17)
        self.assertEqual(b['blind']['delivered']['unknown'], 280)

    def test_equal_proposals(self):
        p, e = demo.fixture_run('policy', tie=True)
        c = audit(p, pin(p), e, pin(e))
        self.assertEqual(c['reclaims']['total'], 17)
        self.assertFalse(any(x['changed'] for x in c['details']))
        self.assertEqual(c['unique']['brain']['total'], 35)

    def test_unbound(self):
        with self.assertRaises(ValueError):
            audit(self.frozen, '0'*64, self.ev, pin(self.ev))
        ev = deepcopy(self.ev)
        ev['events'][0]['motion'] = 'fallback'
        with self.assertRaises(ValueError):
            audit(self.frozen, pin(self.frozen), ev, pin(self.ev))

    def test_partial_repeated_or_swapped(self):
        for operation in ('missing', 'duplicate', 'swap'):
            e = deepcopy(self.ev)
            q = e['events']
            if operation == 'swap':
                q[0], q[2] = q[2], q[0]
            elif operation == 'duplicate':
                q.append(q[0])
            else:
                q.pop()
            self.rejected(e)

    def test_no_origin_or_input_laundering(self):
        for i, field, value in [(0, 'decision', 'unknown'), (0, 'choice', 1), (0, 'input', pin(0)),
                                (0, 'rows', [pin(0)]*8), (1, 'decision', 'policy'), (1, 'motion', 'unknown'),
                                (1, 'response', pin(0)), (1, 'block', pin(0)), (0, 'status', 'policy')]:
            e = deepcopy(self.ev)
            e['events'][i][field] = value
            self.rejected(e)
        p, e = demo.fixture_run('blind')
        e['events'][0]['decision'] = 'policy'
        with self.assertRaises(ValueError):
            audit(p, pin(p), e, pin(e))

    def test_host_invariants_still_apply(self):
        ev = deepcopy(self.ev)
        ev['trace']['rounds'][1]['dispatch']['adaptive']['writer'] = 'motor'
        self.rejected(ev)
        ev = deepcopy(self.ev)
        ev['trace']['grants']['fixed'][0]['returned'] = False
        self.rejected(ev)
        ev = deepcopy(self.ev)
        ev['trace']['wall_ns'] = 1
        self.rejected(ev)

    def test_unobserved_is_not_success(self):
        d = demo.Probe('policy')
        d.workers['brain'] = instrument(d.workers['brain'], 'brain', self.frozen,
                                        lambda k, h: ('policy', 'unknown'), [].append)
        with self.assertRaises(ValueError):
            d.run()
        self.assertEqual(len(d.sent), 1)
        with self.assertRaises(ValueError):
            d.run()
        self.assertEqual(len(d.sent), 1)

    def test_cli(self):
        with TemporaryDirectory() as tmp:
            p, e, o = (Path(tmp)/x for x in ('plan', 'ev', 'out'))
            p.write_bytes(host.encode(self.frozen))
            e.write_bytes(host.encode(self.ev))
            cmd = [sys.executable, '-B', '-I', str(HERE.parents[2]/'scripts/vla_diag_rua.py'), 'origin-score',
                   '--plan', str(p), '--pin', pin(self.frozen), '--evidence', str(e), '--seal', pin(self.ev)]
            out = subprocess.check_output(cmd + ['--out', str(o)])
            self.assertEqual(json.loads(out), self.card)
            self.assertNotEqual(subprocess.run(cmd + ['--out', str(o)], capture_output=True).returncode, 0)
            self.assertEqual(json.loads(o.read_bytes()), self.card)
            p.write_bytes(b'{"tracked":null,' + p.read_bytes()[1:])
            self.assertNotEqual(subprocess.run(cmd, capture_output=True).returncode, 0)


if __name__ == '__main__':
    unittest.main()
