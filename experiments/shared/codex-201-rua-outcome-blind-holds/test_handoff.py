from tempfile import TemporaryDirectory
from pathlib import Path
import unittest

import handoff201 as h


class Handoff(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.grant = h.contract(6)

    def test_locked(self):
        self.assertEqual(self.grant['transfer'],'f4c6e45ea97a344e564357840afc9715fb201b411983784fc4b7957962c8b05e')
        self.assertEqual(len(self.grant['tickets']),14)
        self.assertEqual(self.grant['tickets'][-1]['mode'],'views_only')
        self.assertRaises(ValueError,h.contract,5)

    def test_no_reissue(self):
        with TemporaryDirectory() as d:
            source = Path(d)
            (source/'episodes').mkdir()
            pin = h.reserve(source,self.grant)
            self.assertEqual(h.verify_source(source,self.grant),pin)
            self.assertRaises(ValueError,h.reserve,source,self.grant)
            (source/'s6.lock'/'pid').touch()
            self.assertRaises(ValueError,h.verify_source,source,self.grant)

    def test_partial_blocks(self):
        with TemporaryDirectory() as d:
            source = Path(d)
            (source/'episodes'/self.grant['tickets'][-1]['key']).mkdir(parents=True)
            self.assertRaises(ValueError,h.reserve,source,self.grant)
            self.assertFalse((source/'s6.lock').exists())

    def test_receiver(self):
        with TemporaryDirectory() as d:
            target = Path(d)
            h.save(target/'forwarded-6.json',self.grant)
            self.assertEqual(h.receive(target,6),h.sha(h.encode(self.grant)))
            (target/'session-6').mkdir()
            self.assertRaises(ValueError,h.receive,target,6)
            h.save(target/'forwarded-7.json',self.grant)
            self.assertRaises(ValueError,h.receive,target,7)
