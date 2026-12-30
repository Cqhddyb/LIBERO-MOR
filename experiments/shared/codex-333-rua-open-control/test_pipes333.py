"""Synthetic binary interoperability and shutdown checks; contains no real observations."""
from io import BytesIO
from pathlib import Path
import sys
import tempfile
from time import perf_counter_ns
import unittest

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import open_worker333 as wire


def faulty(kind):
    # Only used as a child test fixture. Never start this function with a real policy.
    if kind == 'silent':
        import time
        time.sleep(30)
        return
    prev = None
    while True:
        event = wire.receive(sys.stdin.buffer)
        if event is None:
            break
        nonce, obs = event
        out = wire.response('skill', nonce, obs.digest(), np.zeros((10,7), dtype=np.float32))
        if kind == 'short':
            sys.stdout.buffer.write(out[:-1])
            return
        sys.stdout.buffer.write(out if prev is None or kind != 'stale' else prev)
        sys.stdout.buffer.flush()
        prev = out
    if kind == 'extra':
        sys.stdout.buffer.write(b'!')
    if kind == 'error':
        raise SystemExit(2)


if __name__ == '__main__' and sys.argv[1:2] == ['--fixture']:
    faulty(sys.argv[2])
    raise SystemExit(0)

import exercise333 as demo
import example333 as example
import open_pipes333 as pipes
from open_pipes333 import oc


def bad(kind):
    return [sys.executable,'-B','-I',str(Path(__file__).resolve()),'--fixture',kind]


class ShortReads(BytesIO):
    def read(self, n):
        return super().read(min(n, 137))


class Wire(unittest.TestCase):
    def setUp(self):
        self.obs = oc.observe('握紧\nrelease', example.Display().observe())
        self.nonce = bytes(range(16))
        self.digest = bytes.fromhex(self.obs.digest())
        self.block = np.zeros((10,7),dtype=np.float32)
        self.block[0,1] = -0.
        self.data = pipes.request(self.obs, self.nonce)

    def test_fragmented_request_no_metadata_and_explicit_end(self):
        stream = ShortReads(self.data)
        nonce, obs = wire.receive(stream)
        self.assertEqual(nonce, self.nonce)
        self.assertEqual(obs.digest(), self.digest)
        self.assertEqual(tuple(obs), tuple(self.obs))
        self.assertFalse(any(v.flags.writeable for v in obs.arrays()))
        self.assertEqual(len(self.data), wire.HEADER.size+len(obs.text.encode())+wire.BODY)
        self.assertIsNone(wire.receive(stream))

    def test_worker_round_trip_preserves_signed_zero_and_framing(self):
        out = BytesIO()
        wire.serve('upper', lambda _: (False,self.block), incoming=ShortReads(self.data), outgoing=out)
        result = pipes.decode(out.getvalue(), 'upper', self.nonce, self.obs)
        self.assertIs(result[1],False)
        self.assertEqual(result[2].tobytes(), self.block.tobytes())

    def test_unknown_role_packet_or_challenge(self):
        msg = wire.response('skill', self.nonce, self.digest, self.block)
        for role, nonce, obs in [('upper',self.nonce,self.obs),('skill',b'0'*16,self.obs),
                                 ('skill',self.nonce,self.obs._replace(text='different'))]:
            with self.subTest(role=role), self.assertRaises(ValueError):
                pipes.decode(msg, role, nonce, obs)
        for wrong in (msg+b'1', msg[:-1], b'xyz!'+msg[4:]):
            with self.assertRaises(ValueError):
                pipes.decode(wrong, 'skill', self.nonce, self.obs)

    def test_invalid_instructions_and_truncated_frames(self):
        for data in (self.data[:4], self.data[:-1]):
            with self.assertRaises(EOFError):
                wire.receive(ShortReads(data))
        for text in ('a'*(wire.MAX_TEXT+1), '   '):
            with self.assertRaises(ValueError):
                pipes.request(self.obs._replace(text=text), self.nonce)
        with self.assertRaises(ValueError):
            wire.receive(BytesIO(wire.HEADER.pack(wire.VERSION,self.nonce,65535)))

    def test_nonfinite_or_outside_range_at_either_end(self):
        for value in (1.01, -1.01, np.nan, np.inf):
            self.block[0,0] = value
            with self.assertRaises(ValueError):
                wire.response('skill', self.nonce, self.digest, self.block)
            raw = wire.ACK.pack(wire.REPLY, self.nonce, self.digest, 2)+self.block.astype('<f4').tobytes()
            with self.assertRaises(ValueError):
                pipes.decode(raw, 'skill', self.nonce, self.obs)
        with self.assertRaises(ValueError):
            wire.response('upper', self.nonce, self.digest, (1, np.zeros((10,7),np.float32)))


class Subprocess(unittest.TestCase):
    def setUp(self):
        self.obs = oc.observe(example.TEXT, example.Display().observe())
        self.cut = perf_counter_ns()+10_000_000_000

    def test_same_content_replayed_answer_rejected(self):
        with self.assertRaisesRegex(ValueError, 'unmatched response'):
            with pipes.peer(bad('stale'), 'skill') as call:
                self.assertEqual(call(self.obs,self.cut)[0], self.obs.digest())
                call(self.obs,self.cut)

    def test_worker_eof_or_unsolicited_bytes(self):
        for kind, error in [('error',ValueError), ('extra',ValueError), ('short',EOFError)]:
            with self.subTest(kind=kind), self.assertRaises(error):
                with pipes.peer(bad(kind), 'skill') as call:
                    call(self.obs,self.cut)

    def test_blocked_write_included_in_timeout(self):
        with self.assertRaises(TimeoutError):
            with pipes.peer(bad('silent'), 'skill', timeout_ns=200_000_000) as call:
                call(self.obs,self.cut)

    def test_bad_finalization_is_not_permission_to_redeliver(self):
        with tempfile.TemporaryDirectory() as tmp:
            reg = example.registration()
            world = example.Display()
            with self.assertRaises(pipes.BadExit) as caught:
                pipes.execute(tmp, reg, 'direct', example.TEXT, world.observe(), world.step,
                              demo.example_argv('upper'), bad('extra'))
            self.assertEqual(caught.exception.record['executed'], 280)
            self.assertEqual(world.ticks, 280)
            self.assertTrue((Path(tmp)/(oc.trial_key(reg, 'direct')+'.spent')).is_file())

    def test_complete_interoperability(self):
        result = demo.exercise()
        self.assertEqual((result['paired_queries'],result['proposals'],result['acknowledged_ticks']), (112,224,1120))
        self.assertIsNone(result['score'])
        self.assertEqual(result['contrast']['first_command_difference'], 13)
        self.assertEqual(result['contrast']['first_writer_difference'], 10)


if __name__ == '__main__':
    unittest.main()
