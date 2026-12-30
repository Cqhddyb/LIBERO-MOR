from copy import deepcopy
from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import audit299 as a
from audit299 import x,pin,tools


class Crossed(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan,cls.logs,answers = x.matched('dev')
        cls.answers = answers['8B']
        cls.map = a.links('dev')
        cls.card = x.read(HERE/'card.json')
        cls.profile = pin('external reader round trip')
        cls.log = dict(tools.adapter.binding(cls.plan,cls.profile),events=[
            dict(question=k,answer=choice,wait_ns=1) for k,choice in cls.answers.items()])

    def test_external_same_grade(self):
        out = a.grade('dev',self.profile,self.log,pin(self.log))
        self.assertEqual(out['orders'],self.card['dev']['8B'])
        self.assertFalse(out['live_episode'])

    def test_wrong_receipt(self):
        other = deepcopy(self.log)
        other['events'][0]['wait_ns'] += 1
        self.assertRaises(ValueError,a.grade,'dev',self.profile,other,pin(self.log))
        other['events'].pop()
        self.assertRaises(ValueError,a.grade,'dev',self.profile,other,pin(other))

    def test_constant_answers_mask_errors(self):
        responses = dict.fromkeys(self.answers,'B')
        for group in a.evaluate('dev',responses):
            for rule,n in [('verified',0),('first_wins',8),('second_wins',8),('exchanged',16)]:
                row = group[rule]
                self.assertEqual((row['mismatched'],row['valid_tool_changed']),(n,0))
                self.assertEqual(row['counts'],group['verified']['counts'])

    def test_incorrect_menu_mapping(self):
        items,rows,_ = x.controls()[1]['dev']
        fake = a.panel('dev',self.answers,self.map,0,'verified')
        fake['commands'].popitem()
        self.assertRaises(ValueError,a.check_again,items,rows,self.plan,self.logs['8B'],'verified',0,fake)

    def test_missing_answer_and_unknown_rule(self):
        incomplete = dict(self.answers)
        incomplete.popitem()
        self.assertRaises(ValueError,a.evaluate,'dev',incomplete)
        self.assertRaises(ValueError,a.panel,'dev',self.answers,self.map,0,'ambiguous')

    def test_physics_never_follows_an_image(self):
        for phase,n in [('dev',16),('transfer',584)]:
            for peer in x.PEERS:
                for order in self.card[phase][peer]:
                    source = order['verified']['counts']
                    for name, row in order.items():
                        c = row['counts']
                        self.assertEqual(row['n'],n)
                        self.assertEqual(c['repair_only_witnessed'],source['repair_only_witnessed'])
                        self.assertEqual(c['witnessed']-source['witnessed'],row['delta']['witnessed']['gain']-
                                         row['delta']['witnessed']['loss'])
                        self.assertEqual(row['valid_both']+c['invalid']+row['delta']['invalid']['loss'],n)
                        self.assertLessEqual(row['valid_retry_changed'],row['valid_tool_changed'])
                        if name=='exchanged':
                            for event in ('invalid','retry','second_ok'):
                                self.assertEqual(c[event],source[event])
                        if name.endswith('_wins'):
                            self.assertEqual(row['paired']['correct_witnessed']['n'],0)

    def test_same_total_different_pairing(self):
        group = self.card['transfer']['8B'][2]
        left,right = group['verified'],group['second_wins']
        self.assertEqual(left['counts']['witnessed'],right['counts']['witnessed'])
        self.assertEqual(right['delta']['witnessed'],dict(both=105,gain=11,loss=11))
        self.assertEqual(right['paired']['correct_witnessed'],dict(both=0,gain=0,loss=7,n=0))


if __name__=='__main__':
    unittest.main()
