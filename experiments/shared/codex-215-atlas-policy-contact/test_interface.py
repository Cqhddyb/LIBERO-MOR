"""Independent event recount with no RUA return assumed and no success field added."""
import random
import unittest

import card215 as original
import vla_diag_contact_motion as motion


class TestInterface(unittest.TestCase):
    def test_synthetic(self):
        result = motion.score(motion.example())
        self.assertTrue(result['bilateral_lift'])
        self.assertTrue(result['raised_without_facing_lift'])
        self.assertEqual(result['stage'],'O_no_F')
        self.assertEqual(result['grips'],[4])
        self.assertNotIn('handover',result)
        self.assertNotIn('success',result)

    def test_invalid_packet(self):
        x = motion.example()
        for bad in (dict(x,geometry='other'),dict(x,horizon=5),dict(x,success=True),dict(x,handover=2),
                    dict(x,samples=x['samples'][::-1]),dict(x,samples=x['samples'][:2],horizon=2)):
            with self.assertRaises(ValueError):
                motion.score(bad)
        x['samples'][0][0] = True
        with self.assertRaises(ValueError):
            motion.score(x)

    def test_contact_debounce(self):
        rng = random.Random(215)
        pos = motion.example()['samples'][1][1]
        neg = motion.example()['samples'][0][1]
        for _ in range(32):
            seq = [rng.choice([pos,neg]) for _ in range(280)]
            self.assertEqual(motion.measure(seq),original.events(seq))

    def test_archive(self):
        docs = original.evidence()
        self.assertEqual(len(docs),320)
        for doc in docs:
            samples = doc['samples']
            packet = dict(schema=motion.VERSION,geometry=motion.g.VERSION,horizon=280,
                          samples=[[i,r] for i,r in enumerate(samples,1)])
            self.assertEqual(motion.score(packet),dict(schema=motion.VERSION,geometry=motion.g.VERSION,
                                                      horizon=280,**original.events(samples)))


if __name__ == '__main__':
    unittest.main()
