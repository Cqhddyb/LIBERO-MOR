import unittest

import card165 as c


class Ledger(unittest.TestCase):
    def test_bad_serialization(self):
        for raw in (b'{"a":2,"a":2}\n',b'[1]',b'[1] \n'):
            with self.assertRaises(ValueError):
                c.canonical(raw)

    def test_joined(self):
        report,adapted=c.checked()
        self.assertEqual((report['calls'],report['reused_windows'],report['physical']),(216,72,0))
        self.assertIs(report['ood_eligible'],False)
        for edge,row in adapted.items():
            self.assertEqual((row['demos'],report['base_unique'][edge]['demos']),(24,12))
            for key in ('first_four','last_three'):
                for name,info in row[key]['counts'].items():
                    for metric in ('correct','complete'):
                        self.assertEqual(info[metric],sum(a['adapted'][edge][key]['counts'][name][metric]
                                                         for a in report['arms']))
            for data in (row,report['base_unique'][edge]):
                self.assertEqual(data['changed'],data['last_three']['positions'])
                self.assertEqual(data['last_three']['changes']['updated_to_stale'],dict(gained=0,lost=0))
        self.assertEqual(adapted['close']['last_three']['changes']['switch_to_updated'],dict(gained=29,lost=0))
        self.assertEqual(adapted['open']['last_three']['changes']['switch_to_updated'],dict(gained=12,lost=11))
