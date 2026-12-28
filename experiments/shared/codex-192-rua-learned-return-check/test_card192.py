import unittest

import card192 as card


class LearnedReturnReceipt(unittest.TestCase):
    def test_frozen_counts_and_hashes(self):
        d = card.check()
        self.assertEqual(card.sha(card.encode(d)),'6d56974e64dd9ae16168787fd27175a55f5196c40e1d94ad7d9e1ac97d0706ff')
        self.assertEqual((d['pairs'],d['starts'],d['new_physical_trials']),(24,23,0))
        scores = d['scores']
        self.assertEqual((scores['questions'],scores['unique_gray'],scores['unique_invalid']),(122,26,0))
        all_rows = scores['all']
        self.assertEqual((all_rows['correct_both_orders'],all_rows['constant_all'],all_rows['order_switches']),(4,15,5))
        matched = scores['groups']['matched_origin']
        self.assertEqual((matched['correct_both_orders'],matched['pairs']),(1,16))
        self.assertEqual(sum(o['accepted_success']+o['rejected_failure'] for o in all_rows['orders'].values()),59)

    def test_altered_or_out_of_order_rows(self):
        first,b = card.load()
        rows = b['rows']
        for change in (dict(packet='0'*64),dict(wait_ns=True),dict(answer='yes'),dict(answer='INVALID'),
                       dict(question=rows[1]['question']),dict(verdict=True)):
            with self.subTest(change=change),self.assertRaises(ValueError):
                card.recount(first,dict(b,rows=[dict(rows[0],**change),*rows[1:]]))
        for broken in (rows[1:],rows[::-1],rows+[rows[0]]):
            self.assertRaises(ValueError,card.recount,first,dict(b,rows=broken))

    def test_cross_reference_model_and_host(self):
        a,b = card.load()
        calls = b['calls']
        for change in (dict(prompt='b'*64),dict(tokens=13),dict(local_ns=0),dict(answer='INVALID')):
            with self.subTest(change=change),self.assertRaises(ValueError):
                card.recount(a,dict(b,calls=[dict(calls[0],**change),*calls[1:]]))
        self.assertRaises(ValueError,card.recount,a,dict(b,calls=calls[:-1]))
        self.assertRaises(ValueError,card.recount,a,dict(b,roster='a'*64))
        self.assertRaises(ValueError,card.recount,dict(a,part='rest'),b)
        b['gate']['checks'][0]['response']='0'*64
        self.assertRaises(ValueError,card.recount,a,b)
