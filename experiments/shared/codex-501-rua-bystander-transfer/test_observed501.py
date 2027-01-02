from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import observed501 as o
import recount501 as a


class ObservedOnly(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.params = o.plans()
        cls.archive = o.bank.unpack(o.HERE/'observed.json.gz')
        cls.report = o.read(o.HERE/'report.json')

    def reject(self,idx,modify):
        doc = deepcopy(self.archive)
        modify(doc['positions'][idx])
        with self.assertRaises(ValueError):
            o.derive(*self.params,doc)

    def test_two_readers(self):
        self.assertEqual(a.audit(self.report),a.REPORT)
        self.assertEqual(o.derive(*self.params,self.archive),self.report['rows'])
        self.assertEqual(o.summary(self.report['rows']),self.report['card'])

    def test_missing_or_borrowed(self):
        self.reject(37,lambda x:x.update(record=self.archive['positions'][1]['record']))
        self.reject(33,lambda x:x.update(status='replayed'))
        self.reject(36,lambda x:x['record'].update(motion=None))
        self.reject(5,lambda x:x.update(record=None,receipt=None,status='not_issued'))

    def test_wrong_direction(self):
        self.reject(35,lambda x:x['record']['answer'].update(side=0))
        self.reject(5,lambda x:x['record'].update(cross=[]))
        self.reject(36,lambda x:x.update(receipt='0'*64))

    def test_wrong_clock_or_control(self):
        self.reject(30,lambda x:x['record']['grants'][0].update(returned=False))
        self.reject(0,lambda x:x['record']['motion'].update(sim_us=0))
        self.reject(4,lambda x:x['record'].update(replayed='0'*64))

    def test_no_imputation(self):
        for i in (5,33,34,35,36,37,63):
            rows = deepcopy(self.report['rows'])
            rows[i]['strict']=False
            with self.assertRaises(ValueError):
                o.summary(rows)

    def test_missing_not_random(self):
        for k in ('match','strict'):
            both = self.report['card']['matched'][k]['net_bounds']
            self.assertLess(both[0],0)
            self.assertGreater(both[1],0)


if __name__=='__main__':
    unittest.main()
