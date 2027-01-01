from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[3]/'scripts'))
import vla_diag_rua_carry_compensation as card


class Core(unittest.TestCase):
    def test_sibling_branches(self):
        raw = b''.join(struct.pack('<7f', t/300, -t/300, -0., 0., -0., .5, -1.) for t in range(280))
        for lost in (2,9):
            a, one = card.intervene(raw, lost, False)
            b, two = card.intervene(raw, lost, True)
            self.assertNotEqual(a, b)
            self.assertEqual(one['prefix'], two['prefix'])
            self.assertEqual(one['nonplanar'], two['nonplanar'])
            self.assertEqual(two['changed'], list(range(129,129+lost))+list(range(146,154)))
            self.assertEqual(card.intervene(raw,lost,True,received=b)[1], two)
            with self.assertRaises(ValueError):
                card.intervene(raw,lost,True,received=a)
            for t in range(280):
                self.assertEqual(b[28*t+8:28*t+28], raw[28*t+8:28*t+28])

    def test_bad_delivery(self):
        for raw in (bytes(7840), bytes(7839), struct.pack('<f', float('nan'))+bytes(7836)):
            with self.assertRaises(ValueError):
                card.intervene(raw, 2, True)

    def test_threshold(self):
        rows = [[0]*18 for _ in range(146)]
        rows[124][0] = -800
        rows[145][0] = 64200
        self.assertTrue(card.progress(rows,0,[220000,0])['reached'])
        self.assertFalse(card.progress(rows,1,[220000,0])['reached'])
        rows[145][0] -= 1
        self.assertFalse(card.progress(rows,0,[220000,0])['reached'])

    def test_choices(self):
        for flag in (False,True):
            self.assertFalse(card.choose(flag,flag))
            self.assertTrue(card.choose(not flag,flag))
            self.assertEqual(card.decision(False,True,flag)['rescue'], flag)
            self.assertEqual(card.decision(True,False,flag)['harm'], flag)
            self.assertFalse(card.decision(True,True,flag)['informative'])
        with self.assertRaises(ValueError):
            card.choose(None,False)
        with self.assertRaises(ValueError):
            card.decision(False,None,True)

    def test_reply_margin(self):
        self.assertTrue(card.timely(350000000))
        self.assertFalse(card.timely(350000001))


if __name__ == '__main__':
    unittest.main()
