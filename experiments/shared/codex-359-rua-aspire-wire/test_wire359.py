"""Offline tests: no checkout, subprocess, simulator or gateway required."""
from copy import deepcopy
import json
import unittest

from session359 import HERE, RGB, Session, commands, digest, live, packet, unpack
from verify359 import verify


class TestWire(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = json.loads((HERE/'receipt.json').read_bytes())
        cls.rows = commands()

    def mutate(self, change):
        doc = deepcopy(self.doc)
        change(doc)
        doc['sha256'] = digest({k: v for k, v in doc.items() if k != 'sha256'})
        with self.assertRaises(ValueError):
            verify(doc, self.rows)

    def test_complete(self):
        out = verify(self.doc, self.rows)
        self.assertEqual((out['archive_commands'], out['archive_channels'], out['archive_gripper_values'],
                          out['archive_feedback']), (111, 1554, 222, 111))
        self.assertEqual((out['rgb_reads'], out['captures'], out['cache_hits']), (14, 11, 3))
        self.assertIsNone(out['model_score'])

    def test_command_loss(self):
        for key in ('grippers', 'groups', 'qpos', 'steps', 'end'):
            self.mutate(lambda d: d['sessions'][1]['events'][9].update({key: 0}))
        self.mutate(lambda d: d['sessions'][1]['events'].pop(10))

    def test_mask_width_order(self):
        data = packet(self.rows[0])
        self.assertEqual(unpack(data), self.rows[0])
        for mutate in (lambda d: d['joint']['mask'].__setitem__(0, 1),
                       lambda d: d['right/joint']['values'].pop(),
                       lambda d: d['joint']['values'].__setitem__(0, float('nan')),
                       lambda d: d.update(joint=d.pop('joint'))):
            bad = deepcopy(data)
            mutate(bad)
            with self.assertRaises(live.HostError):
                unpack(bad)

    def test_atomic_and_reference(self):
        s = Session('archive', self.rows, self.doc['source']['manifest049'])
        with self.assertRaises(live.HostError):
            s.read({'keys': [RGB, 'private/object_pose']}, {})
        self.assertFalse(s.rgb_cache)
        s.dispatch('action', {'steps': 1, 'groups': packet(self.rows[0])}, [])
        with self.assertRaises(live.HostError):
            s.dispatch('read', {'keys': ['exam/frame'], 'ref': 'old'}, [])
        with self.assertRaises(live.HostError):
            s.dispatch('action', {'steps': 1, 'groups': packet(self.rows[1])}, [])
        self.assertEqual(len(s.sink), 1)

    def test_exam_freeze(self):
        self.mutate(lambda d: d['sessions'][1]['skills'].update(manifest='0'*64))
        self.mutate(lambda d: d['sessions'][1]['events'][6].update(inherited=False))
        self.mutate(lambda d: d['sessions'][2]['events'][15].update(rejected=False))
        self.mutate(lambda d: d['sessions'][2]['events'][14].update(pixels='1'*64))

    def test_refund_and_negative_controls(self):
        self.mutate(lambda d: d['sessions'][0]['events'][16].update(left=5))
        self.mutate(lambda d: d['sessions'][3]['events'][8]['result'].update(ok=True))
        self.mutate(lambda d: d['sessions'][4]['events'][9]['result'].update(error='invalid_request'))
        self.mutate(lambda d: d['sessions'][4].update(remaining=0))

    def test_no_credit_or_identity_drift(self):
        self.mutate(lambda d: d.update(real_inference=1))
        self.mutate(lambda d: d['sessions'][1].update(score=1))
        self.mutate(lambda d: d['sessions'][1].update(host_events='0'*64))
        self.mutate(lambda d: d['source'].update(roborsi='0'*40))
        self.mutate(lambda d: d['source']['imports'].update(extra='1'*64))
        self.mutate(lambda d: d['sessions'].reverse())


if __name__ == '__main__':
    unittest.main()
