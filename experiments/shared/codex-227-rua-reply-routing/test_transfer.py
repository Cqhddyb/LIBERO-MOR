from contextlib import redirect_stdout
from io import StringIO
import unittest

from example227 import example
import independent227
import route227 as r


class Transfer(unittest.TestCase):
    def test_future_binding(self):
        self.assertEqual(example(),{'episode-0':'RETRACT','episode-1':'RETRY'})

    def test_original_and_independent(self):
        doc = r.check('transfer')
        out = StringIO()
        with redirect_stdout(out):
            independent227.recount('transfer')
        self.assertEqual(out.getvalue().splitlines()[-1],r.digest(doc))
        for group,expected in [('living',(16,6,3,10,5,1,3)),('tray',(32,17,4,28,17,0,4))]:
            panel = doc['panels'][group]
            phases = panel['checks']
            for phase in phases.values():
                self.assertEqual(phase['in_order_verified'],panel['episodes'])
                self.assertEqual(phase['reversed_verified'],panel['episodes'])
            bound,wrong = (panel['report'][key] for key in ('bound','positional_reversed'))
            self.assertEqual((bound['done'],bound['strict']),(wrong['done'],wrong['strict']))
            self.assertEqual((panel['pairs'],phases['release']['changed_pairs'],phases['report']['changed_pairs'],
                              panel['release']['eligible'],panel['release']['appropriate'],bound['false_done'],
                              wrong['false_done']),expected)
            self.assertEqual(panel['release']['reversed_appropriate'],0)
