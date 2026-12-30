import sys
from pathlib import Path
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import train339 as fit
from vision339 import features, route, Centers


def flat(x):
    return bytes([x])*(256*256*3)


class Vision(unittest.TestCase):
    def test_tiles(self):
        raw = bytearray(flat(0))
        raw[(16*256+32)*3+2] = 11
        tile = features(bytes(raw))
        self.assertEqual((tile[1,2,2],tile.sum()), (11,11))
        with self.assertRaises(ValueError):
            features(b'')

    def test_tie(self):
        learner = Centers([(flat(0),False),(flat(254),True)]*2)
        self.assertFalse(learner.swap(flat(127)))
        self.assertTrue(learner.swap(flat(128)))
        self.assertFalse(learner.swap(flat(126)))

    def test_large_int(self):
        learner = Centers([(flat(0),False),(flat(255),True)]*3)
        self.assertEqual(learner.distances(flat(255)),[(3*255*256)**2*768,0])
        with self.assertRaises(ValueError):
            Centers([(flat(255),True)]*4)

    def test_split(self):
        jobs = fit.schedule()
        self.assertEqual(len({j['seed'] for j in jobs.values()}),8)
        for tag in fit.TRAIN:
            self.assertNotIn('alphabet_soup',jobs[tag]['scene'])
            self.assertNotIn('cream_cheese',jobs[tag]['scene'])
        self.assertEqual({j['seed'] for t,j in jobs.items() if t in fit.TAGS},{38030490,67813480})

    def test_reversal(self):
        self.assertEqual([route(g,s) for s in (False,True) for g in ('ap','ar')],['ap','ar','ar','ap'])
        with self.assertRaises(ValueError):
            route('ap',None)
