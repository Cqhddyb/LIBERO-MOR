from pathlib import Path
import sys
from copy import deepcopy
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import parity305 as p


class Parity(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.book = p.v1.read(HERE/'selftest.json')
        cls.old = p.baseline()

    def test_physical(self):
        result = p.verify(self.book)
        self.assertEqual(result['invariants'],'b6a498fdc7b613627bc0ee16c7fea08b176b5401b93fb06953a750ec34816f5f')
        self.assertEqual(result['ledger'],'ac0ff8fa9359084d06de0b82ccb30c9d01077830d22c97a14a08de997f3fb5dc')
        self.assertEqual(result['card'],'9d150f3362f5a6faf2cb8f4d9599ebfba8d5569bfd909fc8616760bd2e0fbc4f')

    def test_incompatible(self):
        with self.assertRaises(ValueError):
            p.v1.score(self.book,p.NEW)
        with self.assertRaises(ValueError):
            p.match(self.old,self.old)

    def test_packet_or_verdict(self):
        for fn in [lambda r:r[1]['receipt']['decisions'][1].update(packet=p.pin('new')),
                   lambda r:r[0]['replay'].update(ticks=560),lambda r:r[3]['receipt'].update(outcome=None)]:
            rows = deepcopy(self.book['records'])
            fn(rows)
            with self.assertRaises(ValueError):
                p.match(self.old,rows)

    def test_resealed_cache_hit(self):
        book = deepcopy(self.book)
        book['records'][2]['camera']['hits'] = 1
        book['digest'] = p.pin(book['records'])
        with self.assertRaises(ValueError):
            p.app.score(book,p.NEW)


if __name__ == '__main__':
    unittest.main()
