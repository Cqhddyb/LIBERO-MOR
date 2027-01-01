"""No GPU, real policy, simulation or task inputs."""
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent/'claude-002')]
import transport468 as transport
from transport468 import p


class Contract(unittest.TestCase):
    def setUp(self):
        self.obs = transport.public(transport.frame(1, 'test'))

    def test_original_state_bytes(self):
        ref = HERE.parent/'claude-002/pifast_worker.py'
        self.assertEqual(sha256(ref.read_bytes().replace(b'\r\n', b'\n')).hexdigest(),
                         '50debd7ebe64737cd404c358d8432f05b28c8140793b25d151c18831c7094bc2')
        import pifast_worker as source
        self.assertEqual(Path(source.__file__).resolve(), ref)
        rng = np.random.default_rng(60500)
        for q in [np.array([0, 0, 0, w]) for w in [-1, 1]] + list(rng.normal(size=(128, 4))):
            self.obs['robot0_eef_quat'] = (q / np.linalg.norm(q)).astype(np.float32)
            old = source.build_state8(*(self.obs[k] for k in p.PROP))
            new = p.observation(self.obs)['observation/state']
            self.assertEqual(new.tobytes(), old.tobytes())

    def test_observation(self):
        for name in self.obs:
            with self.assertRaises(ValueError):
                p.observation({k: v for k, v in self.obs.items() if k != name})
        for k, x in [('id', 7), ('instruction', '  '), ('instruction', False), (p.FRONT, np.zeros((1, 2))),
                     ('robot0_eef_quat', np.zeros(4, np.float32)), ('robot0_eef_pos', np.ones(3)),
                     ('robot0_gripper_qpos', np.array([np.inf, 1.], np.float32))]:
            with self.assertRaises(ValueError):
                p.observation(dict(self.obs, **{k: x}))
        old = p.observation(self.obs)
        for name in self.obs:
            changed = dict(self.obs)
            if name == 'instruction':
                changed[name] = 'Different instruction'
            else:
                changed[name] = self.obs[name].copy()
                changed[name].flat[0] += 1 if name in (p.FRONT, p.WRIST) else .001
            self.assertNotEqual(p.fingerprint(p.observation(changed)), p.fingerprint(old))

    def test_refuse_changed_resources_before_loading(self):
        p.verify_code()
        manifest = p.source_record(HERE/'sources.json')
        with TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            name = next(iter(manifest['fast']))
            (root/name).write_text('bad codec')
            with self.assertRaisesRegex(ValueError, 'codec changed'):
                p.processor_factory(root, manifest)
            with self.assertRaises(ValueError):
                p.processor_factory(root, dict(manifest, fast={}))
            with self.assertRaises(ValueError):
                p.verify_checkpoint(root, manifest)
            (root/'fake').write_text('{}')
            with self.assertRaises(ValueError):
                p.source_record(root/'fake')

    def test_logged_before_failure_no_repeat(self):
        with TemporaryDirectory() as temp:
            path = Path(temp).resolve()/'journal'
            def fail(data):
                records = [json.loads(row) for row in path.read_bytes().splitlines()]
                self.assertEqual(len(records), 3)
                self.assertEqual(records[2]['attempt']['input'], p.fingerprint(data))
                raise TimeoutError('artificial lost response')
            load = (SimpleNamespace(infer=fail), int, None)
            with patch.dict(os.environ, VLA_FAST_AUDIT=str(path)), patch.object(p, 'load', return_value=load):
                actor = p.Policy()
                with self.assertRaises(ValueError):
                    actor.predict(self.obs)
                actor.reset()
                with self.assertRaises(TimeoutError):
                    actor.predict(self.obs)
                with self.assertRaises(ValueError):
                    actor.reset()
                with self.assertRaises(ValueError):
                    actor.predict(self.obs)
                with self.assertRaises(ValueError):
                    p.Policy()
            self.assertEqual(len(path.read_bytes().splitlines()), 3)

    def test_private_receipt_loss(self):
        with TemporaryDirectory() as temp:
            path = Path(temp).resolve()/'journal'
            with patch.dict(os.environ, VLA_FAST_AUDIT=str(path)), \
                    patch.object(p, 'load', return_value=(SimpleNamespace(), int, None)):
                actor = p.Policy()
                actor.reset()
                path.write_bytes(b'')
                with self.assertRaisesRegex(ValueError, 'truncated'):
                    actor.predict(self.obs)
                with self.assertRaises(ValueError):
                    actor.reset()

    def test_no_loader_with_unverified_environment(self):
        with patch.dict(os.environ, HF_HUB_OFFLINE='0'):
            with self.assertRaises(ValueError):
                p.load()
        self.assertNotIn('jax', sys.modules)

    def test_transport(self):
        expected = json.loads((HERE/'transport.json').read_bytes())
        self.assertEqual(transport.run(), expected)
        self.assertEqual(expected['statuses'], dict(decoded=110, missing_header=2))

    def test_reject_forged_status_or_missing_journal(self):
        with self.assertRaises(ValueError):
            transport.verify_journal([])
        with self.assertRaises(ValueError):
            transport.verify_journal([dict(interface=p.INTERFACE)]*227)


if __name__ == '__main__':
    unittest.main()
