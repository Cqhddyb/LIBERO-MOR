"""Evidence tests: changed assignments, disagreement with historical whole-arm error, late state drift."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import audit268 as a


class Audit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pilot = a.load('pilot.json.gz',a.PILOT)

    def test_coverage(self):
        _,_,verified = a.checked(self.pilot)
        self.assertEqual(set(verified),{0,1})
        self.assertTrue(all(len(v)==4 for v in verified.values()))

    def test_partial(self):
        for rows in (self.pilot[:-1],self.pilot[::-1],self.pilot[:4]*2):
            with self.assertRaises(ValueError):
                a.checked(rows)

    def test_wrong_residual(self):
        rows = deepcopy(self.pilot)
        rows[0]['wire']['squared'] *= .99
        with self.assertRaisesRegex(ValueError,'recompose'):
            a.checked(rows)

    def test_wrong_physical(self):
        for key in ('commands_sha256','end'):
            rows = deepcopy(self.pilot)
            rows[0]['physical'][key] = 'e'*64
            with self.assertRaises(ValueError):
                a.checked(rows)

    def test_state_before_command(self):
        rows = deepcopy(self.pilot)
        rows[1]['change']['first_state'] = 120
        with self.assertRaises(ValueError):
            a.checked(rows)


if __name__=='__main__':
    unittest.main()
