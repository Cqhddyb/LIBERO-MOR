"""Dry file handoff; synthetic byte streams, no calls to the dispatcher."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import receive483 as rx
from test483 import tape
from receive483 import budget, digest, save, sha


class TestReceive(unittest.TestCase):
    def test_anchor_paths(self):
        root = Path('private')
        roster = dict(jobs=[dict(key=x) for x in ('a', 'b', 'c', 'd')])
        self.assertEqual(rx.anchors(root, roster, 1), [root/'c', root/'d'])

    def test_received_and_drift(self):
        with TemporaryDirectory() as temp:
            store = Path(temp).resolve()
            left, right = tape(False), tape(True)
            sent, proof = budget.deliver(left, right, 200_000_000)
            camera = [bytes([i])*(3*256*256) for i in range(3)]
            screen = {'test':True}
            key = digest(['example', proof])
            _, reset, _ = rx.identities(key)
            job = dict(key=key, pair=0, index=0, proof=proof, start=digest('start'), bddl=sha(b'BDDL'))
            source = dict(jobs=[dict(key='ref1'),dict(key='ref2')])
            units = []
            for k, data in [('ref1',left), ('ref2',right), (key,sent)]:
                path = store/k
                path.mkdir()
                rx.put(path/'frames.bin', b''.join(camera))
                rx.put(path/'applied.bin', data)
                motion = dict(key=k, sim_us=14_000_000, states=digest('states'), start=job['start'], signals=list(range(280)),
                              raw=digest('raw'), commands=sha(data))
                units.append(dict(motion=motion, views=list(map(sha,camera)), camera_ns=100,
                                  wall_ns=200, screen=digest(screen), prefix_states=digest('prefix')))
            rx.put(path/'input.bddl', b'BDDL')
            rx.put(path/'sent.bin', sent)
            save(path/'issued.spent', key)
            save(path/'job.json', job)
            (store/reset).mkdir()
            save(store/reset/'owner', key)
            args = (source, {0:dict(screens=[screen])}, dict(units=units[:2]))
            rx.confirm(store, job, units[2], args, sent)
            units[2]['motion']['signals'][149] = 1000  # One tick before first allowed difference.
            with self.assertRaises(ValueError):
                rx.confirm(store, job, units[2], args, sent)


if __name__ == '__main__':
    unittest.main()
