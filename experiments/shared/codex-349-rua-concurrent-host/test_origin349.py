"""Origin is part of a sample; no foreign or stale sample may reach the next actor."""
from copy import deepcopy
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parent))
import origin349 as demo
from origin349 import oc, origin, one, episode, pin, Source


class Origin(unittest.TestCase):
    def setUp(self):
        self.src = Source(0)
        self.stamp = self.src.position()
        self.sample = self.src.measured_proprio()

    def test_alias_requires_episode(self):
        other = Source(1).measured_proprio()
        self.assertEqual(self.sample.fields, other.fields)
        self.assertEqual(self.stamp.state, other.stamp.state)
        with self.assertRaisesRegex(ValueError,'wrong episode'):
            origin.accept(self.stamp, other)

    def test_capture_does_not_share_buffers(self):
        values = self.src.proprio()
        sample = origin.freeze(self.stamp,values)
        values[origin.FIELDS[0]][0] = 9
        restored, _ = origin.accept(self.stamp,sample)
        self.assertEqual(restored[origin.FIELDS[0]][0],0)
        self.assertFalse(restored[origin.FIELDS[0]].flags.writeable)
        self.assertEqual(set(restored),set(oc.INPUTS[2:]))

    def test_missing_stamp_or_wrong_tick_type(self):
        with self.assertRaisesRegex(ValueError,'stamp required'):
            origin.accept(self.stamp, self.src.proprio())
        for tick in (False,0.,-1,281):
            with self.assertRaises(ValueError):
                origin.accept(self.stamp,self.sample._replace(stamp=self.stamp._replace(tick=tick)))

    def test_invalid_field(self):
        bad = self.src.proprio()
        for a in (np.array([np.nan,0,0]),np.zeros(2),np.zeros(3,dtype=np.int32),np.ones(3)*1e90):
            with self.assertRaises(ValueError):
                origin.freeze(self.stamp, dict(bad,robot0_eef_pos=a))
        with self.assertRaises(ValueError):
            origin.freeze(self.stamp, dict(bad,privileged=1))
        with self.assertRaises(ValueError):
            origin.freeze(self.stamp, dict(bad,robot0_eef_quat=np.zeros(4)))

    def test_reuse_or_move(self):
        gate = origin.Guard(self.src,episode(0))
        gate.proprio()
        with self.assertRaises(ValueError):
            gate.proprio()
        class Moving(Source):
            def measured_proprio(self):
                sample = super().measured_proprio()
                self.ticks += 1
                return sample
        with self.assertRaisesRegex(ValueError,'motion'):
            origin.Guard(Moving(0),episode(0)).proprio()

    def test_receipt_against_original_inputs(self):
        with TemporaryDirectory() as store:
            _,reg,wire,record,log = demo.run(store,0)
        def check(doc, seal=None):
            return origin.verify(reg,wire,record,episode(0),doc,seal or pin(doc))
        self.assertEqual(check(log),dict(measurements=281,delivered_to_each=28,score=None))
        for key, value in [('proprio',pin('unknown')),('stamp',dict(tick=10,episode=episode(1),state=record['states'][10]))]:
            bad = deepcopy(log)
            bad['rows'][10][key] = value
            with self.assertRaises(ValueError):
                check(bad)
        bad = deepcopy(log)
        bad['rows'][3]['proprio'] = pin('tampered, not delivered')
        with self.assertRaisesRegex(ValueError,'unbound'):
            check(bad,pin(log))
        bad['rows'].pop()
        with self.assertRaisesRegex(ValueError,'missing'):
            check(bad)

    def test_complete_fixture(self):
        with TemporaryDirectory() as store:
            card = demo.exercise(store)
        self.assertEqual(oc.encode(card),oc.encode(oc.read(demo.HERE/'origin.json')))
        self.assertEqual(card['counts'],dict(positive=843,foreign=1686,previous=840,
                                             wrong_state=843,only_episode_differs=562))
        self.assertEqual(card['interrupted'],dict(simulator_steps=10,captures=1,responses=2,
                         host_executed=None,host_acknowledged=9,stop='unknown_execution'))
        self.assertTrue(card['synthetic'])
        self.assertIsNone(card['score'])


if __name__=='__main__':
    unittest.main()
