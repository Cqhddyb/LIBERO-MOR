import asyncio
import unittest
from unittest.mock import patch

import numpy as np

from frame_ipc import VIEWS, ipc, probe
from roborsi_live_host import HostConfig, HostError, LiveHost


class NativeFrame(unittest.TestCase):
    @patch.object(ipc.secrets, 'token_urlsafe', return_value='-local-test-token')
    def test_real_size_roundtrip(self, _):
        rng = np.random.default_rng(98)
        rgb = {key:rng.integers(1, 256, size=(256,256,3), dtype=np.uint8) for key in VIEWS}
        clean, masked = [probe(rgb, cond) for cond in ('clean','vision_occlusion')]
        self.assertNotEqual(clean['observation_ref'], masked['observation_ref'])
        self.assertEqual(set(clean['pixel_changes'].values()), {0})
        self.assertEqual(set(masked['pixel_changes'].values()), {128**2})
        self.assertEqual(masked['host_fetches'], 1)

    def test_encoded_value_and_array_attachment(self):
        from aspire_worker_adapter import _encoded_items
        from io import BytesIO
        depth = np.arange(12, dtype=np.float32).reshape(3,4)
        items, blobs = _encoded_items({'exam/frame':3, 'view/front/depth':depth})
        self.assertEqual(items['exam/frame'], {'value':3})
        self.assertEqual(items['view/front/depth']['index'], 0)
        self.assertEqual(items['view/front/depth']['format'], 'npy')
        self.assertTrue(np.array_equal(np.load(BytesIO(blobs[0]), allow_pickle=False), depth))

    def test_bad_dimensions_and_packet_limit(self):
        packed = ipc._pack(np.ones((2,3,3), dtype=np.uint8))
        for shape in ([3,3,3], [0,3,3], [1,3], [True,2,3]):
            with self.assertRaises(ipc.IpcError):
                ipc._unpack(dict(packed, shape=shape))
        async def oversize():
            reader = asyncio.StreamReader(limit=ipc.MAX_MESSAGE)
            reader.feed_data(b'x'*ipc.MAX_MESSAGE + b'\n')
            await ipc._receive(reader)
        with self.assertRaises(ipc.IpcError):
            asyncio.run(oversize())

    def test_expiration_and_provider_aliasing(self):
        cfg = HostConfig(phase='exam', seed=0, available_keys=VIEWS, step_budget=1,
                         task=dict(suite='libero_spatial', task_id=1, seed_index=0, init_state_id=16,
                                   sealed_holdout_touched=False), manifest_sha256='a'*64)
        def provider(frame, keys):
            return {k:np.full((1,1,3), 1+frame, np.uint8) for k in keys}
        host = LiveHost(cfg, observation_provider=provider, action_executor=lambda payload, n:n)
        image = host.read(VIEWS)[VIEWS[0]]
        ref = host.events[-1]['observation_ref']
        image[:] = 0
        self.assertTrue(host.read(VIEWS, ref=ref)[VIEWS[0]].all())
        post = host.action({}, steps=1)['observation_ref']
        with self.assertRaises(HostError):
            host.read(VIEWS, ref=ref)
        self.assertTrue((host.read(VIEWS, ref=post)[VIEWS[0]] == 2).all())
        with self.assertRaises(HostError):
            host.read(['robot/state'], ref=post)

    def test_only_public_worker_calls(self):
        with self.assertRaises(ipc.IpcError):
            ipc._HostDispatcher._resolve(object(), 'host')
