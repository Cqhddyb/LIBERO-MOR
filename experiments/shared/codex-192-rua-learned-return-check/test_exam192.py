import unittest

import exam192 as x
from exam192 import api


class ReturnCheck(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pairs,cls.groups = x.examples()
        cls.q,cls.cells = api.grid(cls.pairs)

    def test_questions_do_not_disclose_source_or_label(self):
        spec,qs = x.frozen()
        self.assertEqual(x.sha(x.encode(spec)),'56e839bac974221b325d1c06ac04c0ea8635dddeb6db843d6b6281478c464aa2')
        self.assertEqual(self.q,qs)
        self.assertEqual(len(qs),122)
        for k,v in qs.items():
            self.assertEqual(set(v),{'text','rgb'})
            self.assertNotRegex(v['text'].lower(),'source|positive|negative|tbd|molmo|strict|camera id')
            self.assertEqual(api.key(v['text'],v['rgb']),k)

    def test_constant_is_not_discrimination(self):
        for word in api.WORDS:
            doc = api.grade(self.pairs,dict.fromkeys(self.q,word),self.groups)
            self.assertEqual(doc['unique_gray'],26)
            self.assertEqual(doc['all']['correct_both_orders'],0)
            self.assertEqual(doc['all']['constant_all'],24)
            self.assertEqual(doc['groups']['matched_origin']['pairs'],16)

    def test_missing_is_not_invalid(self):
        replies = dict.fromkeys(self.q,'INVALID')
        self.assertEqual(api.grade(self.pairs,replies)['all']['invalid_pairs'],24)
        replies.popitem()
        self.assertRaises(ValueError,api.grade,self.pairs,replies)

    def test_order_flips(self):
        answers = dict.fromkeys(self.q,'REJECT')
        for c in self.cells:
            answers[c['positive',0]] = 'ACCEPT'
        val = api.grade(self.pairs,answers)['all']
        self.assertEqual(val['order_switches'],24)
        self.assertEqual(val['correct_both_orders'],0)
        self.assertEqual(val['orders']['ACCEPT_listed_first']['correct_pair'],24)
        self.assertEqual(val['orders']['REJECT_listed_first']['correct_pair'],0)

    def test_wrong_rgb_and_foreign_packet(self):
        self.assertRaises(ValueError,api.payload,dict(text='one',rgb=['a'*64,'b'*64]),dict.fromkeys(['a'*64,'b'*64],api.GRAY))
        k = x.frozen()[0]['pilot'][0]
        row = dict(answer='REJECT',question=k,packet=x.packet_pins()[k],wait_ns=1)
        self.assertEqual(x.transcript([row],[k]),{k:'REJECT'})
        self.assertRaises(ValueError,x.transcript,[dict(row,packet='f'*64)],[k])
        self.assertRaises(ValueError,x.transcript,[row,row],[k,k])
