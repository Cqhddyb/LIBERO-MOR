import unittest
from unittest.mock import patch

import cross228 as c


class Registration(unittest.TestCase):
    def test_ids(self):
        groups = c.frozen()['panels']
        ids = []
        for name,count in [('living',4),('tray',8)]:
            for split,m in [('development',1),('transfer',4)]:
                subset = groups[name][split]
                self.assertEqual(len(subset),count*m)
                ids.extend(subset)
        self.assertEqual(len(set(ids)),60)

    def test_pilot_required(self):
        with patch.object(c,'PILOT',None):
            self.assertRaises(ValueError,c.check,'transfer')
