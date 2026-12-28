from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import resume197 as c


class Unissued(unittest.TestCase):
    def test_replay_is_not_exclusivity(self):
        ds = c.interrupted()
        self.assertEqual(ds[-1]['ticket']['slot'],84)
        self.assertRaises(ValueError,c.p.check,84,ds[-1])
        self.assertEqual(c.p.slots(4)[-3:],[85,86,87])

    def test_pristine_tail_only(self):
        with TemporaryDirectory() as name:
            root = Path(name)
            ds = c.interrupted()
            f = root/'session-4'
            f.mkdir()
            c.save(f/'assigned.json',dict(roster=c.p.locked()[1],slots=c.p.slots(4)))
            c.save(f/'synthetic.json',c.read(c.p.molmo.reference.HERE/'profile.json'))
            for d in ds:
                key = d['ticket']['key']
                path = root/key
                path.mkdir()
                c.save(path/'attempt.json',d['ticket'])
                c.save(path/'receipt.json',d)
                c.save(path/'replay.lock',key)
                c.save(path/'replay.json',dict(key=key,digest=d['replay']))
            self.assertEqual(c.authorize(root),(85,86,87))
            (root/c.ticket(86)['key']).mkdir()
            self.assertRaises(ValueError,c.authorize,root)
