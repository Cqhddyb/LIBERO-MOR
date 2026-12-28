from contextlib import redirect_stdout
from copy import deepcopy
from io import StringIO
import unittest

import cross228 as c
import independent228 as audit


class Pilot(unittest.TestCase):
    def test_recount(self):
        x = c.check('development')
        out = StringIO()
        with redirect_stdout(out):
            audit.recount('development')
        self.assertEqual(c.digest(x),c.PILOT)
        self.assertEqual(out.getvalue().splitlines()[-1],c.PILOT)
        for name,loss in [('living',1),('tray',6)]:
            s = x['panels'][name]['result']['scheduled']
            self.assertEqual(s['all']['strict']['loss'],loss)
            self.assertEqual(s['all']['strict']['gain'],0)
            self.assertEqual(s['normal']['strict']['loss'],0)

    def test_rebinding_physical_source_fails(self):
        for name in ('living','tray'):
            x,y = c.original.parent(name)[:2]
            for channel in ('goal','physical'):
                item = deepcopy(x)
                if channel=='physical':
                    item['row'][channel] = y['row'][channel]
                else:
                    item['row'][channel] = 'bp'
                item['row']['replay'] = c.digest(item['row']['physical'])
                self.assertRaises(ValueError,c.arm,name,item)
