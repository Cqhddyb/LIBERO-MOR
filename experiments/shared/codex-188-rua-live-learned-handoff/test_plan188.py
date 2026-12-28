from collections import Counter
from hashlib import sha256
import unittest

import numpy as np

import plan188 as p
from plan188 import live


def raw(k):
    return dict(frame=k,robot0_eef_pos=np.zeros(3),robot0_eef_quat=np.array([0.,0.,0.,1.]),
                robot0_gripper_qpos=np.zeros(2))


def sample(obs):
    k = obs['frame']
    actions = np.full((10,7),k/300,dtype=np.float32)
    actions[:,3] = -0.
    actions[:,6] = -.125
    return sha256(str(k).encode()).hexdigest(),actions


class Wire(unittest.TestCase):
    def test_matched_budget(self):
        for path,cut in live.ARMS:
            blocks = live.blocks(path,cut)
            self.assertEqual(sum(n for t,n,w in blocks),280)
            self.assertEqual(len(blocks),28+(cut==145))
            self.assertEqual(sum(n for t,n,w in blocks if w=='skill'),cut if path=='SD' else 0)
            self.assertEqual([t for t,n,w in blocks if n<10],[] if cut==140 else [140,275])
            self.assertIn((cut,10,'direct'),blocks)
        for args in [('DD',True),('DS',10),('SD',0),('DD',280)]:
            with self.assertRaises(ValueError):
                live.blocks(*args)

    def test_fresh_after_grant(self):
        traces = {}
        for path,cut in live.ARMS:
            seen = []
            def step(u):
                seen.append(u)
                return raw(len(seen))
            tape,r = live.execute(path,cut,'pick',raw(0),step,sample)
            self.assertEqual(len(seen),280)
            self.assertEqual(r['returned'],0 if path=='DD' else 14+(cut==145))
            self.assertEqual(r['actionable'],r['returned'])
            self.assertTrue(np.signbit(tape[:,3]).all())
            self.assertTrue((tape[:,6]==-.125).all())
            self.assertEqual(tape[cut,0],np.float32(cut/300))
            self.assertEqual(traces.setdefault(cut,tape.tobytes()),tape.tobytes())
        self.assertEqual(traces[140][:145*28],traces[145][:145*28])
        self.assertNotEqual(traces[140][145*28:],traces[145][145*28:])

    def test_no_padding_or_retry(self):
        for bad in (np.ones((9,7),np.float32),np.ones((10,7)),np.full((10,7),2.,np.float32),
                    np.full((10,7),float('nan'),np.float32)):
            with self.assertRaises(ValueError):
                live.execute('SD',145,'pick',raw(0),lambda u:self.fail(),lambda obs:('e'*64,bad))
        attempted = []
        def lost(u):
            attempted.append(u)
            raise OSError('unconfirmed')
        with self.assertRaises(OSError):
            live.execute('SD',145,'pick',raw(0),lost,sample)
        self.assertEqual(len(attempted),1)

    def test_deadline(self):
        times = iter([1,2,102])
        with self.assertRaises(ValueError):
            live.execute('SD',145,'pick',raw(0),lambda u:self.fail(),sample,
                         clock=lambda:next(times),wall_ns=100)

    def test_frozen_and_balanced(self):
        jobs,pin = p.locked()
        self.assertEqual(pin,'e567351aa03f0ff24824af0e0b7ab219cbe84224d7a54a19c7280d7be6e7db92')
        self.assertEqual(sorted(i for s in range(-1,8) for i in p.slots(s)),list(range(128)))
        self.assertEqual(len({j['start'] for j in jobs}),8)
        self.assertEqual(len({j['native'] for j in jobs}),32)
        self.assertEqual(len({j['key'] for j in jobs}),128)
        for i in range(4):
            self.assertEqual(Counter((j['path'],j['cut']) for j in jobs[i::4]),dict.fromkeys(live.ARMS,8))
        for i in (True,-1,128):
            with self.assertRaises(ValueError):
                p.ticket(i)
