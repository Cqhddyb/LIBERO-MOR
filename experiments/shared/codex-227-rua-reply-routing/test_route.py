import unittest

import route227 as r


class Routing(unittest.TestCase):
    def test_roster(self):
        panels = r.frozen()['panels']
        for name,n in [('living',8),('tray',16)]:
            for split,size in [('development',n),('transfer',4*n)]:
                jobs = panels[name]['splits'][split]['trials']
                self.assertEqual(len({t['id'] for t in jobs}),size)
                self.assertEqual(len(jobs),size)
                self.assertTrue(all(len(t['packets'])==4 for t in jobs))

    def test_equal_input_not_a_ticket(self):
        qs = [r.Question(str(i),str(i),240,'release','a'*64,('RETRY','RETRACT'),None) for i in (0,1)]
        for words in (['RETRY','RETRACT'],['RETRACT','RETRACT'],['INVALID','RETRY']):
            a,b = (r.route(qs,words,o) for o in r.ORDERS)
            self.assertEqual(a,b)
            self.assertNotEqual(a[0]['question']['episode'],a[1]['question']['episode'])
            self.assertEqual([d['answer'] for d in b],[x if x!='INVALID' else None for x in words])
        self.assertRaises(ValueError,r.route,qs,['RETRY','RETRACT'],(0,0))
        self.assertRaises(ValueError,r.route,qs,['DONE','RETRACT'],(0,1))

    def test_error_breakdown_is_not_done_count(self):
        correct = r.declarations([True,False],['DONE','FAILED'])
        wrong = r.declarations([True,False],['FAILED','DONE'])
        self.assertEqual(correct['done'],wrong['done'])
        self.assertEqual((correct['missed'],correct['false_done']),(0,0))
        self.assertEqual((wrong['missed'],wrong['false_done']),(1,1))
        self.assertEqual(r.declarations([True],['INVALID'])['missed'],0)
