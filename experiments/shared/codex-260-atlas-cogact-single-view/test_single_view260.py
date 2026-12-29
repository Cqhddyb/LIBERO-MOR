import copy
from hashlib import sha256
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import entry260 as entry
import receipt260 as receipt
import transport260 as transport
from transport260 import policy, FrontSkillWire, compare_matched, encode, contract, TEXT, channel


class FrontOnly(unittest.TestCase):
    def setUp(self):
        self.obs = channel(0, 'direct')
        self.spec = contract(policy.INTERFACE)
        self.image = self.obs[policy.CAM]
        self.view = sha256(self.image.tobytes()).hexdigest()
        self.packet = encode(self.obs, self.spec)
        self.block = np.zeros((16, 7), np.float32)
        self.block[:, 0] = np.arange(16) / 16
        self.block[:, 6] = [-0., 0., -0.001, 0.01] * 4

    def audit(self):
        return FrontSkillWire(TEXT, self.view, horizon=16, ticks=16)

    def finished(self):
        a = self.audit()
        a.send(self.packet, self.image)
        a.receive(self.block)
        return a

    def test_real_ipc_fixture(self):
        self.assertEqual(transport.run(), json.loads((HERE/'transport.json').read_bytes()))

    def test_input_projection(self):
        self.assertEqual(self.packet, encode(channel(0, 'delegated'), self.spec))
        self.assertNotEqual(self.packet, encode(channel(1, 'direct'), self.spec))
        self.assertNotEqual(self.packet, encode(dict(self.obs, instruction=TEXT+'!'), self.spec))
        self.assertEqual(self.packet.split(b'\n', 1)[1], self.image.tobytes())
        with self.assertRaises(ValueError):
            policy.observation(self.obs)

    def test_rotation_once(self):
        raw = dict(agentview_image=self.image, instruction=TEXT)
        text, im = policy.observation(raw)
        self.assertEqual(text, TEXT)
        self.assertEqual(im[0, 0].tolist(), [0, 0, 39])
        self.assertEqual(im[-1, -1].tolist(), [2, 0, 0])
        self.assertTrue(im.flags.c_contiguous)
        for bad in (dict(raw, instruction=''), dict(raw, agentview_image=self.image.astype(float)),
                    dict(raw, agentview_image=self.image[:200]), dict(raw, instruction='fake <image>')):
            with self.assertRaises(ValueError):
                policy.observation(bad)

    def test_invalid_packets(self):
        for packet in (self.packet + b'!', self.packet[:-1], self.packet.replace(b'"state"', b'"role":"x","state"'),
                       encode(self.obs, dict(self.spec, uses_proprio=True)),
                       encode(self.obs, dict(self.spec, rgb_views=[policy.CAM, 'robot0_eye_in_hand_image']))):
            with self.assertRaises(ValueError):
                self.audit().send(packet, self.image)
        with self.assertRaises(ValueError):
            self.audit().send(encode(channel(1, 'direct'), self.spec), transport.frame(1))

    def test_gripper_unmodified(self):
        self.block[0, :2] = [1.3, -1.5]
        out = policy.commands(self.block.tolist())
        self.assertEqual(out[0, :2].tolist(), [1., -1.])
        self.assertEqual(out[:, 6].tobytes(), self.block[:, 6].tobytes())
        self.assertLess(self.block[0, 1], -1.)

    def test_invalid_actions(self):
        for bad in (self.block[:15], self.block[:, :6], self.block.astype(int), self.block.astype(bool),
                    self.block + np.nan, self.block + np.inf, np.full((16,7), 1.01)):
            with self.assertRaises(ValueError):
                policy.commands(bad)
        bad = self.block.astype(float)
        bad[0, 0] = 1e200
        with self.assertRaises(ValueError):
            policy.commands(bad)

    def test_reset_and_frozen_runtime(self):
        instance = policy.Policy.__new__(policy.Policy)
        instance.ready = False
        with self.assertRaises(ValueError):
            instance.predict({})
        with patch.dict('os.environ', {}, clear=True), self.assertRaises(ValueError):
            policy.Policy()

    def test_missing_or_duplicate_response(self):
        a = self.audit()
        with self.assertRaises(ValueError):
            a.receive(self.block)
        a.send(self.packet, self.image)
        with self.assertRaises(ValueError):
            a.send(self.packet, self.image)
        with self.assertRaises(ValueError):
            a.finish(self.block)
        with self.assertRaises(ValueError):
            self.finished().receive(self.block)
        with self.assertRaises(ValueError):
            FrontSkillWire(TEXT, self.view, horizon=16, ticks=17)

    def test_byte_vs_numeric_error(self):
        flipped = self.block.copy()
        flipped[0, 6] = 0.
        self.assertTrue(np.array_equal(flipped, self.block))
        discrete = self.block.copy()
        discrete[:, 6] = np.where(discrete[:, 6] >= 0, 1., -1.)
        for wrong in (flipped, discrete, self.block[::-1], self.block[:-1], self.block.astype(float)):
            with self.assertRaises(ValueError):
                self.finished().finish(wrong)
        a = self.finished()
        a.finish(self.block)
        with self.assertRaises(ValueError):
            a.finish(self.block)

    def test_no_credit_for_changed_stream(self):
        r = self.finished().finish(self.block)
        changed = copy.deepcopy(r)
        changed['actions'] = 'f'*64
        self.assertIs(compare_matched(r, changed)['same_actions_given_equal_inputs'], False)
        changed['packets'][0] = 'e'*64
        m = compare_matched(r, changed)
        self.assertEqual(m['first_different_packet'], 1)
        self.assertIsNone(m['same_actions_given_equal_inputs'])
        with self.assertRaises(ValueError):
            compare_matched(r, dict(changed, packets=changed['packets']*2))

    def test_media_digest(self):
        doc = json.loads((HERE/'media.json').read_bytes())
        self.assertEqual(set(doc['pins']), set(policy.FILES))
        self.assertEqual(policy.pin(doc['pins']), policy.INTERFACE['revision'])
        self.assertEqual(policy.SOURCE, doc['source']['sha256'])
        self.assertEqual(policy.SEED, entry.IDENTITY['reset_seed'])
        doc['pins']['norm_stats.json'][0] += 1
        self.assertNotEqual(policy.pin(doc['pins']), policy.INTERFACE['revision'])

    def test_incomplete_source_tree(self):
        manifest = json.loads((HERE/'media.json').read_bytes())
        manifest['source']['files'] = 81
        with patch.object(entry, 'load', side_effect=[json.loads((entry.BASE/'entry.json').read_bytes()), manifest]), \
             self.assertRaisesRegex(ValueError, 'media'):
            entry.report()

    def test_host_and_wire_are_not_interchangeable(self):
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as d:
            kit = Path(d)/'input'
            entry.entry.kit.export(kit, 'pilot')
            jobs = receipt.roster(kit)
        self.assertEqual(len(jobs), 12)
        record, ticket = jobs[0]
        actual = record['expected']
        wire = dict(wire_views={'agentview':actual['rgb']['agentview']}, packets=['d'*64]*35, actions='f'*64)
        receipt.transport(record, actual, wire, 'f'*64)
        for altered in [dict(wire, wire_views=actual['rgb']), dict(wire, packets=wire['packets'][:-1]),
                        dict(wire, actions='e'*64), dict(wire, wire_views={})]:
            with self.assertRaises(ValueError):
                receipt.transport(record, actual, altered, 'f'*64)
        with self.assertRaises(ValueError):
            receipt.transport(record, dict(actual, rgb=wire['wire_views']), wire, 'f'*64)
        with self.assertRaises(ValueError):
            receipt.panel(jobs, [], receipt.pin([]))
        with self.assertRaises(ValueError):
            receipt.verify(record, ticket, {'ticket':jobs[1][1], 'transport':wire, 'actual':actual, 'result':{}})

    def test_rebuild(self):
        r = entry.report()
        self.assertEqual(r, json.loads((HERE/'entry.json').read_bytes()))
        self.assertEqual(r['policy_views'], ['agentview'])
        self.assertEqual(r['reserved_other_keys'], 1230)
        self.assertFalse(r['authorized'])
        self.assertEqual(r['policy_episodes'], 0)
        self.assertIsNone(r['score'])


if __name__ == '__main__':
    unittest.main()
