"""Synthetic controls and read-only failures. No live environment or policy calls."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fixture430 as fx
from vla_diag_rua_tick_audit import audit, STEP, SPAN, EMPTY


class TickTest(unittest.TestCase):
    def setUp(self):
        self.card = fx.read(fx.HERE/'slider.json')
        self.t = self.card['trace']

    def test_example(self):
        self.assertEqual(fx.digest(self.card), '40154f2453b6e083bc07d89917b0fc02e3c60adafa388bef5cf1eb0fdf63f584')
        a = fx.check(self.card)
        self.assertEqual((a['holds'], a['direct'], a['skill'], a['ticks']), (9,211,60,280))
        self.assertEqual(a['next_tick'], dict(skill=1,direct=1,hold=1,terminal=0))

    def test_last_instant(self):
        r = self.t['rows'][0]
        r['seen'] = (r['first']+1)*STEP
        audit(self.t, 20, True)
        r['seen'] += 1
        with self.assertRaisesRegex(ValueError, 'deadline'):
            audit(self.t, 20, True)

    def test_ack(self):
        self.t['confirmed_ns'][1] = 3*STEP-1
        self.assertEqual(audit(self.t, 20, True)['min_slack_ns'], 1)
        self.t['confirmed_ns'][1] += 1
        with self.assertRaisesRegex(ValueError, 'physical tick'):
            audit(self.t, 20, True)

    def test_denied(self):
        with self.assertRaisesRegex(ValueError, 'unauthorized'):
            audit(self.t, 20, False)
        for edit in (lambda t:t['confirmed_ns'].pop(), lambda t:t['grants'].pop(),
                     lambda t:t['rows'][1].update(snapshot=1), lambda t:t['rows'][1].update(frame=20),
                     lambda t:t['rows'][0].update(skill_ns=STEP*3), lambda t:t['rows'][2].update(upper=True),
                     lambda t:t['rows'][2].update(ready=1), lambda t:t['rows'][1].update(selected=EMPTY),
                     lambda t:t['writes_ns'].__setitem__(0,STEP-1), lambda t:t.update(loop_ns=SPAN)):
            trace = deepcopy(self.t)
            edit(trace)
            with self.assertRaises(ValueError):
                audit(trace, 20, True)

    def test_expired_delegation(self):
        r = self.t['rows'][-1]
        r.update(writer='expired',answer=SPAN+1,skill=SPAN+2,result=SPAN+2,ready=SPAN+3,seen=SPAN+4,
                 first=280,count=0,selected=EMPTY,applied=EMPTY)
        a = audit(self.t, 20, True)
        self.assertEqual((a['unused'], a['clipped'], a['holds']), (1,0,20))
        r.update(writer='skill',skill_ns=1,result=SPAN+3,selected='1'*64)
        with self.assertRaisesRegex(ValueError,'skill window'):
            audit(self.t, 20, True)

    def test_undelivered_view(self):
        r = self.t['rows'][-1]
        r.update(writer='unasked',images=SPAN+1,upper=SPAN+1,answer=SPAN+1,upper_ns=0,skill=SPAN+1,
                 result=SPAN+1,ready=SPAN+2,seen=SPAN+3,first=280,count=0,selected=EMPTY,applied=EMPTY)
        self.assertEqual(audit(self.t,20,True)['requests'], 13)
        r['images'] = r['upper'] = r['answer'] = SPAN-1
        with self.assertRaisesRegex(ValueError,'upper skipped'):
            audit(self.t,20,True)

    def test_sensor_or_byte_change(self):
        for edit in (lambda t:t['rows'][0].update(front=EMPTY),lambda t:t['rows'][-1].update(applied='1'*64),
                     lambda t:t.update(commands=EMPTY),lambda t:t['grants'][1].update(remaining=0)):
            doc = deepcopy(self.card)
            edit(doc['trace'])
            with self.assertRaises(ValueError):
                fx.check(doc)


if __name__ == '__main__':
    unittest.main()
