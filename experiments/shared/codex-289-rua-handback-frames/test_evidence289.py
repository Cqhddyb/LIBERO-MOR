from pathlib import Path
import sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parent))
import audit289 as a


class Sealed(unittest.TestCase):
    def test_pilot(self):
        summary,items = a.panel('dev')
        self.assertEqual(len(items),8)
        self.assertEqual(summary['ticks'],4480)
        self.assertEqual(summary['distinct_rgb'],16)
        self.assertEqual(summary['receipts'],a.PILOT)

    def test_side(self):
        with self.assertRaises(ValueError):
            a.panel('remaining')
