import unittest

import align154 as a


class RealReports(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = a.check()

    def test_reject_swaps_and_wrong_physics(self):
        bank = a.e.bank()
        item = next(r for r in self.doc['transfer']['rows']['8b'] if r['actual']!=r['goal'])
        case, = [c for c in a.e.room.PLAN if c.key==item['condition']]
        words = a.observer.f.old.tools(item['actual'])+[item['suffix'],item['before']]
        ph = bank.ends[a.tree.node(case,words[:3])]['physical']['common']
        rgb = bank.question(case,words[:3])[2]
        fp = [ph[k] for k in ('requested','commands','states')]
        question = item['original_question']
        lookup = {item['terminal_question']:item['after']}
        args = [case,words,rgb,fp,item['strict'],question,lookup]
        self.assertEqual(a.attach(*args),item)
        for index,value in ((2,rgb[::-1]),(3,fp[::-1]),(4,not item['strict']),(5,item['terminal_question'])):
            modified = args.copy()
            modified[index] = value
            self.assertRaises(ValueError,a.attach,*modified)
        self.assertNotEqual(item['terminal_question'],a.tree.question_id(a.observer.f.prompt(item['actual']),rgb))

    def test_clock_unknowns_preserved(self):
        part = self.doc['transfer']
        self.assertEqual(part['unique_8b_lookups'],36)
        missing = [r for r in part['rows']['repeat'] if r['status']!='paired']
        self.assertEqual(len(missing),6)
        self.assertEqual(sum(r['strict'] is None for r in missing),2)
        self.assertEqual(sum(r['strict'] is True for r in missing),3)
        self.assertTrue(all(not set(r).intersection(('before','after','terminal_question')) for r in missing))
        self.assertEqual(self.doc['dev']['summary']['repeat']['question_pairs'],0)

    def test_no_model_selection(self):
        for name,corrected,new in [('8b',4,3),('cache',3,1),('2b',0,0)]:
            panel = self.doc['transfer']['summary'][name]
            self.assertEqual(panel['positive']['corrected'],corrected)
            self.assertEqual(panel['negative']['new_errors'],new)
            self.assertEqual(panel['after']['correct_declaration']['n']-panel['before']['correct_declaration']['n'],
                             corrected-new)


if __name__=='__main__':
    unittest.main()
