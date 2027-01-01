"""No physical trials or source tapes."""
from copy import deepcopy
from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fallback441 as f
from test438 import quiet


def unit(opening=False):
    rows = [quiet() for _ in range(280)]
    for k in range(90, 160):
        rows[k][14] = 6
        rows[k][2] = 59000
        if not opening or k < 151:
            rows[k][12], rows[k][13] = 1, 3
    return dict(record=dict(signals=rows), blocks=[dict(axes='same', grip=int(opening and k == 15)) for k in range(28)],
                trace=dict(blocks=[dict(packet=str(j)) for j in range(28)]))


class TestGap(unittest.TestCase):
    def test_changed_fallback(self):
        t = struct.pack('<7f', .2, 0, 0, 0, 0, 0, 1)*280
        for m in f.MODES:
            data = f.patch(t, m)
            self.assertEqual(data[:4200]+data[4480:], t[:4200]+t[4480:])
            self.assertEqual(data[4200:4480], struct.pack('<7f', 0,0,0,0,0,0,1 if m == 'keep' else -1)*10)
        for t in (bytes(7840), struct.pack('<7f', 0,0,0,0,0,0,1)*280):
            with self.assertRaises(ValueError):
                f.patch(t, 'keep')

    def test_first_loss(self):
        a, b = unit(), unit(True)
        r = f.compare(a, b, a['record']['signals'], 0)
        self.assertTrue(r['eligible'] and r['keep']['loaded160'])
        self.assertEqual(r['open']['lost_during_gap'], 152)
        self.assertEqual(r['open']['first_support'], 161)
        self.assertIsNone(r['keep']['lost_during_gap'])

    def test_no_opportunity(self):
        a, b = unit(), unit(True)
        r = deepcopy(a['record']['signals'])
        for rows in (r, a['record']['signals'], b['record']['signals']):
            rows[149] = quiet()
        self.assertFalse(f.compare(a, b, r, 0)['eligible'])

    def test_prefix_and_axis(self):
        a, b = unit(), unit(True)
        b['trace']['blocks'][15]['packet'] = 'other'
        self.assertFalse(f.compare(a, b, a['record']['signals'], 0)['eligible'])
        b['blocks'][16]['axes'] = 'changed'
        with self.assertRaises(ValueError):
            f.compare(a, b, a['record']['signals'], 0)

    def test_support_not_fall(self):
        rows = unit()['record']['signals']
        rows[150:160] = [quiet() for _ in range(10)]
        a = f.measure(rows, 0)
        self.assertTrue(a['loaded150'] and not a['loaded160'])
        self.assertEqual(a['first_support'], 151)
        self.assertIsNone(a['lost_during_gap'])


if __name__ == '__main__':
    unittest.main()
