from collections import Counter
from itertools import product
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[3]/'scripts'))
import vla_diag_rua_intent_exchange as x


def sample():
    scenes = {0:('kitchen',('bowl','cup')),1:('study',('bowl','cup'))}
    records = {}
    for i,slot in enumerate(scenes):
        for g in ('ap-br','ar-bp'):
            for b in ('ap-br','ar-bp'):
                action = 'wait' if g=='ap-br' else 'retry'
                ok = (action=='wait') != bool(i)
                cases = dict(wait={'strict':ok},retry={'strict':not ok})
                records[slot,g,b] = dict(choice=action,text='ask '+g,seen=True,outcomes=dict(cases,text=cases[action]))
    return records,scenes


class Check(unittest.TestCase):
    def test_full_counts(self):
        for choices in product(product(range(3),repeat=2),repeat=3):
            scores = Counter(str(sum(row)+1) for row in product(*choices))
            doc = x.distribution(1,choices)
            self.assertEqual(doc['histogram'],scores)
            x.half_check(1,choices,doc)
        bad = x.distribution(1,[(0,0)])
        bad['histogram']['1'] = 1
        with self.assertRaises(ValueError):
            x.half_check(1,[(0,0)],bad)

    def test_budget_and_coupling(self):
        rows = x.bind(*sample())
        doc = x.report(rows,['strict'])
        self.assertEqual(doc['all']['retries'],4)
        positions = doc['all']['outcomes']['strict']['positions']
        # The best decision on one surface is the worst on the other. Splitting the bit would falsely allow 8.
        self.assertEqual(positions['allocation']['histogram'],{'4':2})
        self.assertEqual(positions['loss'],positions['gain'])
        self.assertEqual(positions['gain'],4)
        self.assertEqual(doc['by_surface']['kitchen']['outcomes']['strict']['positions']['original'],4)
        self.assertEqual(doc['without_surface']['kitchen']['outcomes']['strict']['positions']['original'],0)

    def test_no_choices(self):
        self.assertIsNone(x.distribution(42,[]))
        records,scenes = sample()
        for it in records.values():
            it.update(choice='wait')
            it['outcomes']['text'] = it['outcomes']['wait']
        r = x.report(x.bind(records,scenes),['strict'])['all']
        self.assertIsNone(r['outcomes']['strict']['positions']['allocation'])
        self.assertEqual(r['changed_positions'],0)

    def test_leak_or_partial(self):
        for key,value in [('seen',False),('choice','retry'),('text','unique')]:
            records,scenes = sample()
            records[1,'ap-br','ar-bp'][key] = value
            with self.assertRaises(ValueError):
                x.bind(records,scenes)
        records,scenes = sample()
        del records[0,'ar-bp','ap-br']
        with self.assertRaises(ValueError):
            x.bind(records,scenes)


if __name__=='__main__':
    unittest.main()
