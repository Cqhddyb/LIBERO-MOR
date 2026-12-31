"""Trusted host tests. Only synthetic sensor sources, no robot or model."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from threading import Barrier
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import one_read333 as one
import single_example333 as sample
from single_example333 import fixture, oc, pin, Display


def run(store, source, upper=fixture.upper, skill=fixture.skill, clock=None):
    return one.execute(store, fixture.registration(), 'direct', fixture.TEXT, source.episode,
                       source, upper, skill, clock=clock or fixture.LogicalClock())


class TrustedRead(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with TemporaryDirectory() as root:
            cls.doc = sample.example(root)
        cls.plan = pin(fixture.registration())

    def test_old_commands_grants_and_proposals(self):
        card = one.verify(self.doc, self.plan, pin(self.doc))
        with TemporaryDirectory() as root:
            original = fixture.example(root)
        legacy = oc.verify(original, self.plan, pin(original))
        self.assertEqual(card['comparisons'], legacy['comparisons'])
        self.assertIsNone(card['score'])
        self.assertFalse(card['physical_replay_verified'])
        for actual, old in zip(self.doc['control']['arms'], original['arms'], strict=True):
            for k in ('key','arm','plan','score','grants','ticks','sim_ns'):
                self.assertEqual(actual[k], old[k])
            for q, p in zip(actual['rows'], old['rows'], strict=True):
                self.assertEqual(dict(q, ns=None), dict(p, ns=None))
            report = card['arms'][actual['arm']]
            self.assertEqual(report['camera_pairs'], 28)
            self.assertEqual(report['packets_to_each'], 28)
            self.assertEqual(report['camera_inside_packet_ns'], 28_000)
            self.assertEqual(report['packet_inside_wall_ns'], 84_000)
            self.assertEqual(report['actor_wait_inside_wall_ns'], 56_000)
            self.assertGreater(report['wall_ns'], 140_000)

    def test_two_fresh_workers_per_permission(self):
        from exercise333 import example_argv, decisions
        reg = fixture.registration()
        doc = dict(control=dict(registration=reg, arms=[]), records=[])
        with TemporaryDirectory() as store:
            for expected in self.doc['control']['arms']:
                arm = expected['arm']
                sensor = Display(pin(['pipe', arm]))
                tape, wire, record = one.execute_pipes(store, reg, arm, fixture.TEXT, sensor.episode, sensor,
                                                       example_argv('upper'), example_argv('skill'))
                self.assertEqual(decisions(wire), decisions(expected))
                self.assertEqual(sensor.reads, list(range(0,280,10)))
                self.assertEqual(tape.tobytes(), b''.join(sensor.actions))
                doc['control']['arms'].append(wire)
                doc['records'].append(record)
        card = one.verify(doc, self.plan, pin(doc))
        self.assertEqual(sum(v['camera_pairs'] for v in card['arms'].values()), 112)
        self.assertIsNone(card['score'])

    def test_abnormal_close_is_not_a_receipt(self):
        from contextlib import contextmanager
        from unittest.mock import patch
        import open_pipes333 as pipes
        @contextmanager
        def peer(argv, role):
            predict = fixture.upper if role == 'upper' else fixture.skill
            yield lambda packet, deadline: predict(packet)
            if role == 'skill':
                raise ValueError('unclean close')
        with patch.object(pipes, 'peer', peer), TemporaryDirectory() as store:
            sensor = Display(pin(77))
            with self.assertRaises(pipes.BadExit) as failed:
                one.execute_pipes(store, fixture.registration(), 'direct', fixture.TEXT,
                                  sensor.episode, sensor, [], [])
            self.assertEqual(failed.exception.record['executed'], 280)
            self.assertIsNone(failed.exception.record['score'])
            with self.assertRaises(FileExistsError): run(store, sensor)

    def test_simultaneous_isolated_sources_and_identical_bytes(self):
        sync = Barrier(3, timeout=15)
        def trial(k):
            source = Display(pin(['episode',k]))
            capture = source.capture
            def constant():
                if not source.ticks:
                    sync.wait()
                a,b = capture()
                a.pixels.fill(k)
                b.pixels.fill(255-k)
                return a,b
            source.capture = constant
            seen = []
            def upper(packet):
                self.assertEqual(packet._fields, ('text','front','wrist','state'))
                self.assertEqual((packet.front[0],packet.wrist[-1]), (k,255-k))
                self.assertFalse(any(x.flags.writeable for x in packet.arrays()))
                seen.append(packet)
                return fixture.upper(packet)
            def skill(packet):
                self.assertIs(packet, seen[-1])
                return fixture.skill(packet)
            with TemporaryDirectory() as root:
                tape, wire, _ = run(root, source, upper, skill)
            self.assertEqual(b''.join(source.actions), tape.tobytes())
            self.assertEqual((len(seen), len({q.digest() for q in seen})), (28,1))
            self.assertEqual(source.reads, list(range(0, 280, 10)))
            return wire['rows'][0]['packet']
        with ThreadPoolExecutor(3) as workers:
            self.assertEqual(len(set(workers.map(trial, [13,57,99]))), 3)

    def test_capture_failure_stops_before_either_call(self):
        for fault in ('late','old','other','bad_tick','moved','order','blank','missing','stopped'):
            class Broken(Display):
                def capture(self):
                    a,b = super().capture()
                    if fault=='late': return a,b._replace(stamp=b.stamp._replace(tick=1))
                    if fault=='old': return a._replace(stamp=a.stamp._replace(tick=-1)),b
                    if fault=='other': return a,b._replace(stamp=b.stamp._replace(episode=pin('other')))
                    if fault=='bad_tick': return a._replace(stamp=a.stamp._replace(tick=False)),b
                    if fault=='moved': self.ticks += 1
                    if fault=='order': return b,a
                    if fault=='blank': return a,b._replace(pixels=b.pixels[:0])
                    if fault=='missing': return a,
                    if fault=='stopped': raise ValueError('sensor stopped')
                    return a,b
            with self.subTest(fault=fault), TemporaryDirectory() as store:
                src = Broken(pin('bad'))
                calls = []
                with self.assertRaises(oc.Interrupted) as fail:
                    run(store, src, calls.append, calls.append)
                self.assertEqual(fail.exception.record['phase'], 'observation')
                self.assertEqual((src.reads, calls, src.actions), ([0], [], []))
                with self.assertRaises(FileExistsError): run(store, src)
                self.assertEqual(src.reads, [0])

    def test_partial_execution_retains_spent_key(self):
        class Stale(Display):
            def capture(self):
                a,b = super().capture()
                if self.ticks == 0: self.last = b
                return a,self.last
        with TemporaryDirectory() as store:
            sensor = Stale(pin('one'))
            with self.assertRaises(oc.Interrupted) as fail: run(store, sensor)
            self.assertEqual(fail.exception.record['acknowledged'], 10)
            self.assertEqual(sensor.reads, [0,10])
            with self.assertRaises(FileExistsError): run(store, Display(pin('new')))

    def test_after_step_uncertainty(self):
        class Skips(Display):
            def step(self, command):
                super().step(command)
                self.ticks += 1
        with TemporaryDirectory() as store:
            src = Skips(pin(77))
            with self.assertRaises(oc.Interrupted) as fail: run(store, src)
            self.assertEqual(len(src.actions), 1)
            self.assertIsNone(fail.exception.record['executed'])
            self.assertEqual(fail.exception.record['stop'], 'unknown_execution')

    def test_no_hidden_sensor_access_before_spend_or_after_deadline(self):
        clock = fixture.LogicalClock()
        class Slow(Display):
            def capture(self):
                pair = super().capture()
                clock.t += oc.LIMIT_NS
                return pair
        with TemporaryDirectory() as store:
            src = Slow(pin(3))
            calls = []
            with self.assertRaises(oc.Interrupted) as failed: run(store, src, calls.append, calls.append, clock)
            self.assertEqual(failed.exception.record['stop'], 'deadline')
            self.assertEqual((src.reads, calls), ([0], []))
            with self.assertRaises(FileExistsError): run(store, src)
            self.assertEqual(src.reads, [0])

    def test_physical_divergence_boundary(self):
        doc = deepcopy(self.doc)
        # C and D share 13 actions. The state after action index 12 must be equal.
        doc['records'][3]['states'][13] = pin('wrong state')
        with self.assertRaisesRegex(ValueError, 'physical histories'):
            one.verify(doc, self.plan, pin(doc))
        for record in doc['records']:
            record['states'][13] = pin('same')
        one.verify(doc, self.plan, pin(doc))

    def test_offline_mismatch_after_resealing(self):
        for fault in ('tick','rgb','time','bool','state','source','episode','omit','duplicate','bind',
                      'wrong_pair','packet','order','extra','action','arm'):
            doc = deepcopy(self.doc)
            rec = doc['records'][0]
            item = rec['reads'][0]
            img = item['images'][1]
            wire = doc['control']['arms'][0]
            if fault=='tick': img['stamp']['tick'] = False
            if fault=='rgb': img['rgb'] = pin(100)
            if fault=='time': item['camera_ns'] = wire['rows'][0]['ns']['packet']+1
            if fault=='bool': item['camera_ns'] = True
            if fault=='state': img['stamp']['state'] = pin('other')
            if fault=='source': img['stamp']['episode'] = doc['records'][1]['episode']
            if fault=='episode': rec['episode'] = doc['records'][1]['episode']
            if fault=='omit': rec['reads'].pop()
            if fault=='duplicate': rec['reads'][1] = item
            if fault=='bind': rec['delivered']['wire'] = pin('other')
            if fault=='wrong_pair': rec['reads'][1]['images'] = item['images']
            if fault=='packet': rec['delivered']['observations'][0]['front'] = pin(100)
            if fault=='order': doc['records'].reverse()
            if fault=='extra': rec['score'] = 1
            if fault=='action': wire['rows'][0]['applied'][0] = pin('tampered')
            if fault=='arm': doc['control']['arms'].pop()
            with self.subTest(fault=fault), self.assertRaises(ValueError):
                one.verify(doc, self.plan, pin(doc))
        with self.assertRaises(ValueError): one.verify(self.doc, self.plan, pin('wrong'))
        with self.assertRaises(ValueError): one.verify(self.doc, pin('wrong'), pin(self.doc))


if __name__ == '__main__':
    unittest.main()
