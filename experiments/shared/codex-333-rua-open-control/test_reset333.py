"""Offline tests only. Never construct an environment or issue a reset."""
from pathlib import Path
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import reset333 as r

SEAL = '87d304f35640f5ab19a30a77f00805a3b617be1c672f8173a06a480fb0402d25'


class ResetEvidence(unittest.TestCase):
    def setUp(self):
        self.doc = r.read(HERE/'reset.json')
        self.rows = self.doc['runs']

    def invalid(self, pattern):
        # Also reject broken structure if a new document hash is supplied.
        with self.assertRaisesRegex(ValueError, pattern):
            r.verify(self.doc, r.pin(self.doc))

    def test_published_pair(self):
        self.assertEqual(r.verify(self.doc, SEAL), dict(seal=SEAL, starts=1, resets=2,
                         neutral_ticks=60, pairs=4, inputs_equal=True, participant_calls=0, score=None))
        with self.assertRaisesRegex(ValueError, 'commitment'):
            r.verify(self.doc, self.rows[0]['packet'])

    def test_missing_process(self):
        self.rows.pop()
        self.invalid('both reset')

    def test_wrong_camera_at_same_tick(self):
        self.rows[0]['captures'][1][r.VIEWS[1]]['rgb'] = 'e'*64
        self.invalid('same-tick drift')

    def test_duplicated_streams(self):
        for shot in self.rows[0]['captures']:
            shot[r.VIEWS[1]] = shot[r.VIEWS[0]]
        self.invalid('duplicate cameras')

    def test_constant_image(self):
        for shot in self.rows[0]['captures']:
            shot[r.VIEWS[0]]['std'] = 1
        self.invalid('image statistics')

    def test_state_altered_by_capture(self):
        self.rows[0]['end_after'] = 'a'*64
        self.invalid('changed state')

    def test_equal_but_unstable(self):
        for field, value in [('moving', ['target']), ('true_predicates', [1]), ('mm', True), ('degrees', 5.1)]:
            with self.subTest(field=field):
                for row in self.rows:
                    row['reset'][field] = value
                self.invalid('unstable reset')
                for row in self.rows:
                    row['reset'][field] = [] if type(value) is list else 0

    def test_different_packet_or_trace(self):
        for row, field in [(self.rows[1], 'packet'), (self.rows[0]['reset'], 'trace')]:
            before = row[field]
            row[field] = 'b'*64
            self.invalid('process disagreement')
            row[field] = before

    def test_different_profile(self):
        self.doc['profile']['seed'] += 1
        self.invalid('commitment')

    def test_duplicate_field(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/'broken.json'
            path.write_bytes(b'{"n":1,"n":2}')
            with self.assertRaisesRegex(ValueError, 'duplicate JSON key'):
                r.read(path)


if __name__ == '__main__':
    unittest.main()
