from collections import Counter
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import run321 as r
from run321 import audit as a, h, pin, panel, old, api, bridge


class TestFixture(unittest.TestCase):
    def test_scope(self):
        self.assertFalse({'libero','mujoco','torch','robosuite'} & sys.modules.keys())
        self.assertEqual(pin(r.plan()),r.PLAN)
        for q in panel():
            s = r.control.cpu.scene(q['slot'])
            self.assertEqual(h.instruction(q['objects'],q['goal']),s.detail(q['goal'])['instruction'])
        self.assertEqual(len({q['handback'] for q in panel()}),8)
        self.assertEqual(len({q['question'] for q in panel()}),16)
        self.assertEqual(len({q['reset'] for q in panel()}),4)
        with self.assertRaises(ValueError):
            r.inputs(None,16)

    def test_two_axes(self):
        for i in range(0,16,4):
            rows = panel()[i:i+4]
            self.assertEqual(rows[0]['rgb'],rows[1]['rgb'])
            self.assertNotEqual(rows[0]['rgb'],rows[2]['rgb'])
            self.assertNotEqual(rows[0]['prompts'],rows[1]['prompts'])
            self.assertEqual(rows[0]['prompts'],rows[2]['prompts'])

    def test_untouched_commands(self):
        arms = Counter()
        wrong = 0
        for i,q in enumerate(panel()):
            one,two = old.synthetic(i)
            retry,dest = one=='true','r' if two=='true' else 'p'
            arm,_ = h.route(q['initial'],(retry,dest))
            arms[arm] += 1
            wrong += dest!=q['goal'][-1]
        self.assertEqual(arms,dict.fromkeys(a.score.ARMS,4))
        self.assertEqual(wrong,8)

    def test_actual_bridge(self):
        for i in (0,4,8,12):
            events = []
            ask = r.fixture(i,events)
            q = panel()[i]
            user = h.instruction(q['objects'],q['goal'])
            for j,k in enumerate(api.FIELDS):
                text = api.prompt(user,k)
                rgb = bytes([11+j])*h.SIZE+bytes([23+j])*h.SIZE
                request = api.wire.payload(text,rgb)
                reply = ask(request)
                event = events[-1]
                self.assertEqual(api.wire.parse_reply(reply,event['host']),old.synthetic(i)[j])
                self.assertEqual(len(event['calls']),2-j)
            self.assertNotEqual(events[0]['views'],events[1]['views'])
            self.assertEqual(events[1]['packet'],events[1]['calls'][0]['packet'])
            with self.assertRaises(ValueError):
                ask(request)

    def test_fail_missing(self):
        with self.assertRaises(ValueError):
            a.verify_all([])
        with self.assertRaises(ValueError):
            a.verify(panel()[0],dict(physical=pin('unverified')))


if __name__=='__main__':
    unittest.main()
