import copy
import unittest

import protocol152 as p
import receipts152 as a


class ActualInputs(unittest.TestCase):
    def test_unaltered_gates(self):
        docs = a.gates()
        for h,doc in enumerate(docs):
            self.assertEqual(doc['updates'],0)
            self.assertEqual(p.verify_gate(doc,h),p.digest(doc))
            for change in ('update','camera','language','arm'):
                r = copy.deepcopy(doc)
                if change=='update':
                    r['updates'] = 1
                if change=='camera':
                    r['views'][1][1] = r['views'][1][2]
                if change=='language':
                    r['token_pins'][p.DEV[h]] = 'ab'*32
                if change=='arm':
                    r['inputs'] = p.ARM_PINS[(h+1)%3]
                self.assertRaises(ValueError,p.verify_gate,r,h)

    def test_schedule(self):
        rates = p.read(p.HERE/'rates.json')
        rows = [[i,1.,2.,rate] for i,rate in enumerate(rates,1)]
        a.history(rows,dict(history_digest=p.digest(rows)))
        rows[200][-1] = p.rate(1)
        self.assertRaises(ValueError,a.history,rows,dict(history_digest=p.digest(rows)))


if __name__=='__main__':
    unittest.main()
