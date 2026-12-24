import hashlib
import json
from pathlib import Path
import os
import socket
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch

import numpy as np

from expansion_contract import PINS, check_gate, checked_chunk, camera_pair, verify_snapshot, resolve_egl_device
from policy_ipc_worker import SubprocessPolicyClient


class TestExpansion(unittest.TestCase):
    def test_native_chunks_no_silent_slicing_or_broadcast(self):
        for h in (10, 12):
            self.assertEqual(checked_chunk(np.ones((1, h, 7)), h).shape, (h, 7))
            for x in (np.zeros((2, h, 7)), np.zeros((h + 1, 7)), np.zeros((h, 8)),
                      np.zeros((h, 7), int), np.full((h, 7), np.inf)):
                with self.assertRaises(ValueError):
                    checked_chunk(x, h)

    def test_camera_order_and_flip(self):
        x = np.zeros((256, 256, 3), np.uint8)
        x[0, 1] = 42
        a, b = camera_pair(x, x+1)
        self.assertEqual(a[-1, -2, 0], 42)
        self.assertEqual(b[-1, -2, 0], 43)
        self.assertTrue(a.flags.c_contiguous)

    def test_hash_guard_rejects_wrong_bytes_or_extra_code(self):
        files = {'c.py': [1, hashlib.sha1(b'blob 1\0x').hexdigest()],
                 'weights': [1, hashlib.sha256(b'x').hexdigest()]}
        with tempfile.TemporaryDirectory() as d, patch.dict(PINS, example={'files': files, 'revision': 'ok'}):
            path = Path(d)
            for name in files:
                (path/name).write_bytes(b'x')
            self.assertEqual(verify_snapshot(d, 'example'), 'ok')
            (path/'c.py').write_bytes(b'y')
            with self.assertRaises(ValueError):
                verify_snapshot(d, 'example')
            (path/'c.py').write_bytes(b'x')
            (path/'unexpected.py').touch()
            with self.assertRaises(ValueError):
                verify_snapshot(d, 'example')

    def test_gate_fails_on_nonrepeatability_and_dead_inputs(self):
        info = dict(gpu_name='NVIDIA Test', simulator_modules=[], mujoco_imported_in_worker=False,
                    native_chunk_size=16, replan_horizon=12)
        a = np.zeros((12, 7))
        chunks = [a, a, a+.1, a+.2, a+.3, a+.4]
        check_gate('tbdvla', info, chunks)
        for i in range(1, 6):
            bad = list(chunks)
            bad[i] = a + (.00000001 if i == 1 else 0)
            with self.assertRaises(ValueError):
                check_gate('tbdvla', info, bad)
        with self.assertRaises(ValueError):
            check_gate('tbdvla', dict(info, simulator_modules=['libero']), chunks)

    def test_reset_hides_task_identity(self):
        import io
        client = SubprocessPolicyClient.__new__(SubprocessPolicyClient)
        client.model_id = 'molmoact2_libero'
        client.io = io.BytesIO(b'{"ok":true}\n')
        calls = []
        client._send_json = calls.append
        client.reset(seed=0, suite='SECRET', task_name='SECRET', instruction='move')
        self.assertNotIn('SECRET', json.dumps(calls))

    def test_close_requires_ack_and_clean_exit(self):
        for ack, rc, expected in [(b'{"ok":true}\n', 0, None), (b'{"ok":false}\n', 0, RuntimeError),
                                  (b'', 0, RuntimeError), (b'{"ok":true}\n', 1, RuntimeError),
                                  (b'{"ok":true}\n', None, subprocess.TimeoutExpired)]:
            with self.subTest(ack=ack, rc=rc):
                client = SubprocessPolicyClient.__new__(SubprocessPolicyClient)
                client.model_id = 'tbdvla'
                client._sock, peer = socket.socketpair()
                client.io = client._sock.makefile('rwb')
                client.proc = Mock()
                client.proc.wait.side_effect = [rc] if rc is not None else [subprocess.TimeoutExpired('worker', 30), -9]
                with peer:
                    peer.settimeout(1)
                    peer.sendall(ack)
                    peer.shutdown(socket.SHUT_WR)
                    if expected:
                        with self.assertRaises(expected):
                            client.close()
                    else:
                        client.close()
                        client.close()
                    self.assertEqual(json.loads(peer.recv(100)), {'cmd': 'close'})
                self.assertTrue(client.io.closed)
                self.assertEqual(client._sock.fileno(), -1)
                self.assertEqual(client.proc.kill.called, rc is None)
                self.assertEqual(client.proc.wait.call_count, 2 if rc is None else 1)

    @patch.dict(os.environ, CUDA_VISIBLE_DEVICES='5')
    @patch('expansion_contract._egl_cuda_ordinals')
    def test_cuda_index_is_not_the_egl_index(self, query):
        query.return_value = {6: 0}
        self.assertEqual(resolve_egl_device(5), 6)
        with self.assertRaises(ValueError):
            resolve_egl_device(6)
        for missing_or_ambiguous in ({}, {5: 1}, {1: 0, 2: 0}, {5: 0, 6: 1}):
            query.return_value = missing_or_ambiguous
            with self.assertRaises(RuntimeError):
                resolve_egl_device(5)
