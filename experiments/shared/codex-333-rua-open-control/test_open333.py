"""Data-only callbacks; the fixture has neither assets nor policy checkpoints."""
from copy import deepcopy
from pathlib import Path
import sys
import tempfile
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import example333 as sample
from example333 import oc, Display, LogicalClock, TEXT, upper, skill


def audit(doc):
    return oc.verify(doc, oc.pin(doc['registration']), oc.pin(doc))


class MatchedQuartet(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            cls.doc = sample.example(tmp)
            cls.card = audit(cls.doc)

    def test_writer_divergence_precedes_motion(self):
        card = self.card
        self.assertIsNone(card['score'])
        self.assertFalse(card['physical_replay_verified'])
        rows = card['arms']
        self.assertEqual([rows[k]['returned'] for k in oc.ARMS], [0, 28, 14, 7])
        self.assertEqual(rows['fixed']['actionable_returns'], 27)
        self.assertEqual(rows['hybrid']['accepted_takeovers'], 0)
        self.assertEqual(rows['takeover']['accepted_takeovers'], 7)
        self.assertEqual(rows['takeover']['takeovers_with_distinct_commands'], 7)
        self.assertEqual(len(card['comparisons']), 6)
        self.assertEqual(card['comparisons']['hybrid__takeover'], dict(shared_command_prefix=13,
                         first_writer_difference=10, first_command_difference=13,
                         matched_prefix_queries=2, ticks_different_writer=70, ticks_different_command=98))
        for arm in self.doc['arms']:
            r = rows[arm['arm']]
            self.assertEqual((r['upper_calls'], r['skill_calls']), (28, 28))
            self.assertEqual(r['sim_ns'], 14_000_000_000)
            self.assertEqual(r['direct_ticks'] + r['delegated_ticks'], 280)
            self.assertEqual(r['wall_ns'], sum(r['inside_wall_ns'].values()))
            self.assertEqual(r['wait_inside_wall_ns'], 56_000)
            self.assertTrue(all(row['ns']['skill_wait'] == 1000 for row in arm['rows']))
        d = self.doc['arms'][3]['rows']
        self.assertEqual([r['delegate'] for r in d[:4]], [True, False, False, True])
        self.assertEqual([r['writer'] for r in d[:4]], ['skill', 'direct', 'direct', 'direct'])

    def test_equal_commands_not_a_repair(self):
        def same(p):
            stamp, block = skill(p)
            return stamp, upper(p)[1], block
        with tempfile.TemporaryDirectory() as store:
            doc = sample.example(store, i=1, supervisor=same)
        self.assertEqual([r['arm'] for r in doc['arms']], ['fixed', 'hybrid', 'takeover', 'direct'])
        card = audit(doc)
        self.assertEqual(card['arms']['takeover']['accepted_takeovers'], 7)
        self.assertEqual(card['arms']['takeover']['takeovers_with_distinct_commands'], 0)
        pair = card['comparisons']['hybrid__takeover']
        self.assertIsNone(pair['first_command_difference'])
        self.assertEqual((pair['shared_command_prefix'], pair['matched_prefix_queries']), (280, 28))
        self.assertEqual(pair['first_writer_difference'], 10)

    def test_agreement_checked_only_on_equal_prefix(self):
        doc = deepcopy(self.doc)
        d = doc['arms'][3]['rows']
        d[2]['packet'] = oc.pin('a new state after the changed command')
        audit(doc)
        d[1]['packet'] = oc.pin('not allowed before command divergence')
        with self.assertRaisesRegex(ValueError, 'identical action prefix'):
            audit(doc)

    def test_missing_wrong_duplicate_or_reordered_arm(self):
        for indices in [(0, 1, 2), (0, 1, 2, 3, 3), (0, 1, 2, 2), (1, 0, 2, 3)]:
            with self.subTest(indices=indices), self.assertRaises(ValueError):
                audit(dict(self.doc, arms=[self.doc['arms'][i] for i in indices]))
        with self.assertRaises(ValueError):
            oc.verify(self.doc, oc.pin('new registration'), oc.pin(self.doc))
        with self.assertRaises(ValueError):
            oc.verify(self.doc, oc.pin(self.doc['registration']), oc.pin('other experiment'))

    def test_tampered_receipts_rejected_even_with_a_new_hash(self):
        for path, value in [(['score'], 1), (['injected'], True), (['ticks'], 280.0), (['sim_ns'], 0),
                            (['wall_ns'], oc.LIMIT_NS), (['other_ns'], -1), (['plan'], 'a'*64),
                            (['grants', 0, 'end'], 9), (['grants', 0, 'returned'], 1), (['grants'], []),
                            (['rows', 0, 'delegate'], 1), (['rows', 0, 'tick'], False),
                            (['rows', 0, 'ns', 'dispatch'], 0), (['rows', 1, 'writer'], 'skill'),
                            (['rows', 1, 'upper', 5], 'f'*64), (['rows', 0, 'upper', 0], 'e'*64),
                            (['rows', 1, 'applied', 9], 'a'*64), (['rows', 0, 'skill'], []),
                            (['rows', 1, 'packet'], 'bad')]:
            doc = deepcopy(self.doc)
            node = doc['arms'][3]
            for field in path[:-1]:
                node = node[field]
            node[path[-1]] = value
            with self.subTest(path=path), self.assertRaises(ValueError):
                audit(doc)

    def test_reader_and_duplicate_json_keys(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)/'example.json'
            path.write_bytes(oc.encode(self.doc))
            self.assertEqual(audit(oc.read(path)), self.card)
            path.write_bytes(b'{"x": 1, "x": 2}')
            with self.assertRaises(ValueError):
                oc.read(path)


class OneArm(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store = Path(tmp.name)
        self.world = Display()
        self.clock = LogicalClock()

    def launch(self, *, arm='direct', actor=upper, worker=skill, advance=None, ordinal=0):
        return oc.execute(self.store, sample.registration(ordinal), arm, TEXT, self.world.observe(),
                          self.world.step if advance is None else advance, actor, worker, clock=self.clock)

    def interrupted(self, **kwargs):
        with self.assertRaises(oc.Interrupted) as caught:
            self.launch(**kwargs)
        record = caught.exception.record
        self.assertIsNone(record['score'])
        with self.assertRaises(ValueError):
            oc.audit_arm(sample.registration(), record)
        return record

    def test_data_boundary_and_no_proposal_reuse(self):
        seen = []
        def actor(p):
            self.assertEqual(p._fields, ('text', 'front', 'wrist', 'state'))
            self.assertEqual(p.text, TEXT)
            front, wrist, pose = p.arrays()
            self.assertEqual((front.shape, wrist.shape, pose.shape), ((256, 256, 3), (256, 256, 3), (9,)))
            self.assertEqual(pose[2], np.float32(1.01))  # measured, not shifted Bridge coordinates
            for arr in (front, wrist, pose):
                with self.assertRaises(ValueError):
                    arr.setflags(write=True)
            seen.append(p)
            return upper(p)
        def lower(p):
            self.assertIs(p, seen[-1])
            return skill(p)
        self.launch(arm='fixed', actor=actor, worker=lower)
        self.assertEqual((len(seen), self.world.pictures), (28, 28))
        self.assertLess(len(set(seen)), len(seen))

    def test_false_echo_and_invalid_unused_proposal(self):
        bad = self.interrupted(arm='direct', worker=lambda p: ('e'*64, skill(p)[1]))
        self.assertEqual((bad['phase'], bad['executed']), ('skill', 0))
        bad = self.interrupted(arm='fixed', actor=lambda p: (p.digest(), 1, upper(p)[2]))
        self.assertEqual((bad['phase'], bad['executed']), ('upper', 0))
        self.assertEqual(self.world.ticks, 0)

    def test_normalization_and_shape(self):
        for block in (np.ones((10, 7)), np.zeros((11, 7), np.float32), np.zeros((10, 6), np.float32),
                      np.full((10, 7), np.nan, np.float32), np.full((10, 7), 1.00001, np.float32)):
            with self.assertRaises(ValueError):
                oc._commands(block)
        for name in oc.INPUTS:
            raw = self.world.observe()
            raw[name] = np.zeros(1, dtype=np.float32)
            with self.assertRaises(ValueError):
                oc.observe(TEXT, raw)

    def test_gripper_signed_zero_and_mutable_actor_buffers(self):
        buffer = np.zeros((10, 7), np.float32)
        def actor(p):
            buffer.fill(-0.)
            buffer[:, 6] = np.linspace(-1, 1, 10, dtype=np.float32)
            return p.digest(), True, buffer
        def lower(p):
            buffer.fill(1.)
            return p.digest(), buffer
        tape, _ = self.launch(actor=actor, worker=lower)
        self.assertTrue(np.signbit(tape[:, :6]).all())
        np.testing.assert_array_equal(tape[:10, 6], np.linspace(-1, 1, 10, dtype=np.float32))

    def test_worker_timeout_is_not_a_return(self):
        def timeout(p):
            raise TimeoutError
        r = self.interrupted(worker=timeout, arm='fixed')
        self.assertEqual((r['stop'], r['executed'], r['grants']), ('worker_timeout', 0, []))
        for ordinal in (0, 1):
            with self.assertRaises(FileExistsError):
                self.launch(arm='fixed', ordinal=ordinal)
        self.assertEqual(self.world.ticks, 0)

    def test_late_response_never_applied(self):
        def late(p):
            self.clock.t += oc.LIMIT_NS
            return upper(p)
        r = self.interrupted(arm='fixed', actor=late)
        self.assertEqual((r['stop'], r['phase'], r['executed'], r['grants']), ('deadline', 'upper', 0, []))

    def test_partial_timeout_preserves_only_confirmed_steps(self):
        def slow(action):
            out = self.world.step(action)
            if self.world.ticks == 14:
                self.clock.t += oc.LIMIT_NS
            return out
        r = self.interrupted(arm='fixed', advance=slow)
        self.assertEqual((r['stop'], r['executed'], r['acknowledged_sim_ns']), ('deadline', 14, 700_000_000))
        self.assertEqual(r['ticket_status']['acknowledged'], 4)
        self.assertEqual([g['reason'] for g in r['grants']], ['completed', 'timeout'])
        self.assertEqual(self.world.ticks, 14)

    def test_missing_backend_ack_is_not_zero(self):
        def broken(action):
            out = self.world.step(action)
            if self.world.ticks == 6:
                raise ConnectionError
            return out
        r = self.interrupted(arm='fixed', advance=broken)
        self.assertEqual((r['stop'], r['acknowledged'], r['executed']), ('unknown_execution', 5, None))
        self.assertFalse(r['grants'][0]['returned'])
        with self.assertRaises(FileExistsError):
            self.launch(arm='fixed')
        self.assertEqual(self.world.ticks, 6)

    def test_motor_transport_mutation(self):
        def mutated(action):
            action[6] = 0.
            return self.world.step(action)
        r = self.interrupted(advance=mutated)
        self.assertEqual((r['stop'], r['acknowledged'], r['executed']), ('unknown_execution', 0, None))


if __name__ == '__main__':
    unittest.main()
