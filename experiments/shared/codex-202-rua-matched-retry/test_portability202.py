"""Even two valid pilots cannot grant a placement, repeat a job or transfer a wall clock."""
import copy
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import portability202 as p


class Tests(unittest.TestCase):
    def test_no_authority(self):
        report = p.audit()
        self.assertEqual(report['schedule'],'89e62ea844ef109dff42a5fb26dcfc9638f6bd57d7fa7b77f68d75877ee7dc91')
        self.assertEqual(sum(r['branches'] for r in report['batches']),224)
        self.assertEqual(sum(r['starts'] for r in report['batches']),56)
        self.assertEqual(report['protected'],28)
        self.assertIsNone(report['eligible_now'])
        self.assertIsNone(report['physical_score'])
        self.assertFalse(report['can_issue'] or report['clocks_pooled'])

    def test_different_controller(self):
        a = p.get(p.HERE/'plan.json')['profiles']
        b = p.native.roster()['profiles']
        for k,v in [('horizon',10),('profile','0'*64),('identity',b['molmo']['identity'])]:
            other = copy.deepcopy(b)
            other['tbd'][k] = v
            with self.assertRaises(ValueError):
                p.compare_profiles(a,other)

    def test_handover_is_not_just_an_ordinal(self):
        table,origins,_ = p.retry.inventory()
        pair = [table[0,k] for k in p.ARMS]
        for k,v in [('first_input','0'*64),('rgb',[]),('parent','0'*64),('key',pair[0]['key']),
                    ('index',1),('hold',None),('reuse',True)]:
            other = copy.deepcopy(pair)
            other[1][k] = v
            with self.assertRaises(ValueError):
                p.history_proof(other,origins[0])


if __name__=='__main__':
    unittest.main()
