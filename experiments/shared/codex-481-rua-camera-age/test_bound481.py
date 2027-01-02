from itertools import product
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
from bound481 import ceiling, sql_check, keys


class PacketTests(unittest.TestCase):
    def test_oracle_by_enumeration(self):
        # Exhaust all branch combinations and all policies on two packets.
        for branches in product(list(product([True,False],repeat=2)),repeat=3):
            packets = [b'a',b'a',b'b']
            found = ceiling(packets,branches)
            self.assertEqual(found,sql_check(packets,branches))
            best = max(sum(branches[i][j] for i,j in enumerate([x,x,y])) for x,y in product([0,1],repeat=2))
            self.assertEqual(found['shared_choice'],best)
            self.assertEqual(found['lost_to_aliasing'],found['free_choice']-best)

    def test_which_limit(self):
        branches = [(True,False),(False,True),(True,True),(False,False)]
        a = ceiling([b'x']*4,branches)
        b = ceiling([b'x',b'y',b'y',b'x'],branches)
        self.assertEqual([a['shared_choice'],a['conflicting_packets'],a['no_winning_branch']],[2,1,1])
        self.assertEqual([b['shared_choice'],b['conflicting_packets'],b['no_winning_branch']],[3,0,1])
        self.assertEqual(a['free_choice'],b['free_choice'])

    def test_profile_contains_only_visible_fields(self):
        a = dict(text='Enough?',images=['first','now','wrist'],pair=1,answer=True)
        self.assertEqual(keys(a,5,7),keys(dict(a,pair=2,answer=False),5,7))
        b = dict(a,images=['first','first','wrist'])
        self.assertEqual({k for k,v in keys(a,5,7).items() if keys(b,0,7)[k]!=v},{'front','all','tool'})

    def test_refuse_partial_and_non_boolean(self):
        for tags,outcomes in [([],[]),([b'x'],[]),([b'x'],[(True,1)]),([b''],[(True,True)])]:
            with self.assertRaises(ValueError):
                ceiling(tags,outcomes)


if __name__=='__main__':
    unittest.main()
