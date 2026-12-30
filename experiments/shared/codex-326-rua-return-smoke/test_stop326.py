"""No simulator, worker weights or historical action tapes."""
from pathlib import Path
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE),str(HERE.parents[2]/'scripts')]
import stop326
import vla_diag_rua_return_smoke as s


class StopFixture(unittest.TestCase):
    def test_process(self):
        r = s.exercise()
        self.assertFalse(r['model'] or r['physics'])
        self.assertEqual((r['score'],r['outer'],r['calls'],r['distinct']),(None,24,40,32))
        self.assertFalse({'torch','mujoco','libero','robosuite'}&sys.modules.keys())

    def test_bad_packet(self):
        for msg in [b'{}\n',b'{"rgb":"","text":""}\n',b'{"rgb":"","text":"","session":1}\n']:
            with self.assertRaises(ValueError):
                stop326.respond(msg)
        with self.assertRaises(ValueError):
            stop326.answer('a\nb\nc\nunknown')

    def test_same_counts_wrong_positions(self):
        one,two = [dict(goal=g) for g in ('ar-bp','ap-br')]
        first = dict(calls=[dict(name='location',answer='true'),dict(name='intent',answer='INVALID')])
        d = dict(value='INVALID')
        self.assertEqual(s.stopped(one,[first],[d]),1)
        with self.assertRaises(ValueError):
            s.stopped(two,[first],[d])
        first['calls'][1]['answer'] = 'false'
        second = dict(calls=[dict(name='second_to_basket',answer='INVALID')])
        cmd = dict(value='true')
        self.assertEqual(s.stopped(two,[first,second],[cmd,d]),2)
        with self.assertRaises(ValueError):
            s.stopped(one,[first,second],[cmd,d])
        with self.assertRaises(ValueError):
            s.stopped(two,[first,second,second],[cmd,d,d])
        with self.assertRaises(ValueError):
            s.stopped(two,[first],[cmd])

    def test_no_reuse_or_substitution(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()/'new'
            digest = s.freeze(root)
            self.assertEqual(s.pin(s.entry.v1.read(root/'trial/plan.json')),digest)
            with self.assertRaises(FileExistsError):
                s.freeze(root)
            peer = root/'stop326.py'
            peer.chmod(0o600)
            peer.write_bytes(s.program()+b'\n')
            self.assertNotEqual(s.pin(s.entry.freeze(s.plan()['config']['participant'],peer)),digest)
            with self.assertRaises(ValueError):
                s.verify({},digest,'a'*64)


if __name__=='__main__':
    unittest.main()
