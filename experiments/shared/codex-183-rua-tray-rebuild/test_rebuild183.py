from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[3]/'scripts'))
import vla_diag_rua_tray_rebuild as b


def example(j):
    s,c,r,_ = b.reference()[j]
    return dict(slot=j,index=s['index'],request=c.key,
                checks=dict(prefix=s['branches']['direct']['proof']['prefix'],target_mask=3,
                            grants=deepcopy(r['control']['grants'][:2]),requests=6,captures=6),
                packets=[[q['legacy'],q['reply']['query']] for q in r['queries'][:3]])


class Rebuild(unittest.TestCase):
    def test_splits(self):
        q = b.summary([example(i) for i in b.PAIR],True)
        self.assertEqual((q['starts'],q['prefix_ticks'],q['physical_prefixes']),(2,480,2))
        full = b.summary([example(i) for i in range(36)],False)
        self.assertEqual((full['packet_pairs'],full['prefix_camera_reads'],full['hand_backs']),(108,216,72))
        self.assertEqual(full['new_policy_calls']+full['new_episodes'],0)

    def test_order_and_missing(self):
        for indexes in ((0,0),(3,0),(0,),tuple(range(36))):
            with self.assertRaises(ValueError):
                b.summary([example(i) for i in indexes],True)

    def test_packets(self):
        for stage in range(3):
            for key in range(2):
                doc = example(1)
                doc['packets'][stage][key] = '0'*64
                with self.assertRaises(ValueError):
                    b.validate(1,doc)

    def test_authority_and_counts(self):
        for field,bad in [('target_mask',1),('requests',8),('captures',5),('prefix',['0'*64]*2)]:
            doc = example(0)
            doc['checks'][field] = bad
            with self.assertRaises(ValueError):
                b.validate(0,doc)
        for field,bad in [('end',239),('returned',False),('remaining',41)]:
            doc = example(0)
            doc['checks']['grants'][1][field] = bad
            with self.assertRaises(ValueError):
                b.validate(0,doc)
