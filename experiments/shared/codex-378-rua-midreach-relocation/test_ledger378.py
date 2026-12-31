"""Make an apparently well-formed copy of real evidence, then break the pairing."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import read378 as a


class TestPilot(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = a.verify('pilot')['records'][0]
        cls.seal = a.lock()

    def reject(self, d):
        with self.assertRaises(ValueError):
            a.assess(d,d['index'],self.seal)

    def test_altered_common_images(self):
        d = deepcopy(self.doc)
        # Change the image for *both* branches. The pre-intervention frame must
        # agree even with a different future disturbance for this role.
        for r in d['arms'][5:7]:
            r['images'][0] = 'a'*64
        self.reject(d)
        d = deepcopy(self.doc)
        d['arms'][0]['images'][1] = 'b'*64
        self.reject(d)

    def test_identity_and_denominators(self):
        d = deepcopy(self.doc)
        d['arms'].pop()
        self.reject(d)
        d = deepcopy(self.doc)
        d['arms'][0],d['arms'][1] = d['arms'][1],d['arms'][0]
        self.reject(d)

    def test_resealed_inconsistent_trace(self):
        for field,wrong in [('offset_um',[90000,0,0]),('first16','c'*64),
                            ('command17',self.doc['arms'][1]['trace']['command17'])]:
            d = deepcopy(self.doc)
            r = d['arms'][0]
            r['trace'][field] = wrong
            r['replayed'] = a.pin([r['motion'],r['trace']])
            self.reject(d)


if __name__=='__main__':
    unittest.main()
