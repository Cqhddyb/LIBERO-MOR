from copy import deepcopy
import csv
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bundle390 as kit
from bundle390 import order


class Portable(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.docs, cls.stats = kit.pilot()
        cls.cat = kit.catalog(cls.docs, cls.stats)
        cls.raw, cls.anchor, cls.panel, cls.csv = kit.assemble(cls.docs, cls.stats)

    def test_standalone(self):
        pin = kit.sandbox(self.raw, self.anchor, self.panel, self.stats)
        self.assertEqual(pin, order.digest(order.panel(self.cat, self.panel, kit.HOST)))

    def test_full_pair(self):
        card = order.panel(self.cat, self.panel, kit.HOST)
        self.assertEqual((card['both_strict'],card['one_strict'],card['neither_strict']), (2,0,0))
        self.assertTrue(all(r['swapped_diagnostic_only']['premature'] for r in card['cards']))
        self.assertEqual(card['counts']['wrong_order_strict'], 0)
        self.assertEqual(card['medians_ns']['wait_ns'], 0)
        self.assertFalse(card['certified'])
        self.assertTrue(all(len(r) == 23 for r in csv.reader(self.csv.decode().splitlines())))

    def test_candidate_excluded(self):
        with self.assertRaises(ValueError):
            order.binding(self.cat, 15, 1)
        rejected = deepcopy(self.docs[0])
        for entry in rejected['screens']:
            entry['pixels'][2] = 0
        rejected['arms'] = []
        rows = list(csv.reader(kit.roster([rejected]).decode().splitlines()))
        self.assertEqual(len(rows), 3)
        self.assertEqual(rows[1][8], 'excluded')
        self.assertEqual(rows[2][10:], ['']*13)

    def test_invalid(self):
        edits = (lambda x:x.update(wall_ns=order.task.WALL_NS), lambda x:x.update(wait_ns=True),
                 lambda x:x.update(wait_ns=x['wall_ns']+1), lambda x:x.update(sim_us=14000000),
                 lambda x:x['binding']['screen']['start']['gaps_um'].reverse(), lambda x:x.update(key='f'*64),
                 lambda x:x['signals'].pop(), lambda x:x['binding'].update(first=1))
        for mutate in edits:
            record = deepcopy(self.panel[0])
            mutate(record)
            with self.assertRaises(ValueError):
                order.judge(self.cat, record)

    def test_partial_duplicate_wrong_actor(self):
        for rows, actor in ((self.panel[:-1],kit.HOST), (self.panel[:-1]+self.panel[:1],kit.HOST),
                            (self.panel,'a'*64)):
            with self.assertRaises(ValueError):
                order.panel(self.cat,rows,actor)


if __name__ == '__main__':
    unittest.main()
