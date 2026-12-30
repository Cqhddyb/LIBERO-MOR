import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import plan310 as p


class Registration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = json.loads(p.gzip.decompress(p.PATH.read_bytes()))
        cls.roster = p.released()

    def test_complete(self):
        rows = p.bind(self.roster,self.plan['profiles'],[])
        p.pairs(rows)
        self.assertEqual(p.pin(rows),p.pin(self.plan['rows']))
        self.assertEqual([i for a,b in p.SCOPES.values() for i in range(a,b)],list(range(328)))
        self.assertEqual(self.plan['counts']['matched_table_requests'],308)
        self.assertFalse(self.plan['authorized'])
        self.assertIsNone(self.plan['score'])

    def test_repeat_and_unresolved(self):
        for m in p.MODELS:
            key = self.plan['rows'][-1]['keys'][m]
            with self.assertRaises(ValueError):
                p.bind(self.roster,self.plan['profiles'],[key])
        rows = self.plan['rows']
        with self.assertRaises(ValueError):
            p.pairs(rows[:2]+rows[:-2])

    def test_pair_integrity(self):
        a,b,*rest = self.plan['rows']
        for y in [dict(b,slot=1),dict(b,expected=dict(b['expected'],rgb={})),dict(b,goal=a['goal'])]:
            with self.assertRaises(ValueError):
                p.pairs([a,y]+rest)

    def test_unqualified(self):
        first = next(iter(self.roster))
        row = self.roster[first]
        for entry in [dict(row,reset_ticks=31),dict(row,evidence=dict(row['evidence'],passed=False))]:
            with self.assertRaises(ValueError):
                p.bind({first:entry},self.plan['profiles'],[])


if __name__=='__main__':
    unittest.main()
