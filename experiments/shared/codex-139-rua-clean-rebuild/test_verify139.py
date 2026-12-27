from copy import deepcopy
import unittest

import verify139 as v


class ReceiptTests(unittest.TestCase):
    def test_proof_counts(self):
        data = v.check()
        self.assertEqual((data['layouts'],data['replays'],data['distinct_camera_pairs']),(5,80,135))
        self.assertEqual((data['matched_packet_references'],data['distinct_packets'],data['fresh_model_calls']),(106,58,0))

    def test_incomplete_or_reordered(self):
        doc = v.skill.read(v.HERE/'complete.json')
        for rows in (doc['receipts'][:-1],list(reversed(doc['receipts']))):
            self.assertRaises(ValueError,v.validate,{**doc,'receipts':rows},True)
        self.assertRaises(ValueError,v.validate,doc,False)

    def test_stale_prediction_rejected(self):
        doc = v.skill.read(v.HERE/'complete.json')
        for k,bad in [('init',2),('tool_ns',0),('inputs','wrong'),('prediction','wrong')]:
            item = deepcopy(doc)
            item['estimates'][0][k] = bad
            self.assertRaises(ValueError,v.validate,item,True)


if __name__=='__main__':
    unittest.main()
