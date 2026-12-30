"""In-memory diagnostics on scripted choices. No participant trials, inference or new physics."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import score332 as card
from score332 import b, pin, H


def fake(tab,stop=False):
    rows = []
    for q,_,_ in b.inputs():
        # Every answer says tray, so these artificial commands always wait and send B to the tray.
        loc = dict(name='location',question=pin(q['rgb']),answer='false')
        first = 'INVALID' if stop else 'false'
        intent = dict(name='intent',answer=first)
        decisions = [dict(value=first)]
        outcome = None
        if not stop:
            decisions.append(dict(value='false'))
            outcome = tab[q['slot'],q['goal'],q['initial']][H.route(q['initial'],(False,'p'))[0]]
        rows.append(dict(index=q['index'],events=[dict(calls=[loc,intent])],
                         receipt=dict(decisions=decisions,outcome=outcome)))
    return rows


class TransferReport(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tab = b.r.reference.card.grid(card.receive.reference())
        cls.groups = card.required(cls.tab)

    def test_registration_before_reading(self):
        index = dict(schema='transfer-index-v1',participant='8B',parent=pin(b.parent('8B')),
                     receipts=[pin(i) for i in range(40)])
        self.assertEqual(card.sealed_index(index,pin(index)),'8B')
        for changed in (dict(index,receipts=index['receipts'][:-1]),dict(index,receipts=[pin(1)]*40),
                        dict(index,receipts=index['receipts']+[pin(42)]),dict(index,participant='2B')):
            self.assertRaises(ValueError,card.load,None,changed,pin(changed))
        self.assertRaises(ValueError,card.load,None,index,pin('other'))

    def test_physical_bin_counts(self):
        from collections import Counter
        ref = b.r.reference
        original = ref.frames.inputs()[1]
        labels = Counter(ref.window.window(original[t['source']['index']]['physical']['streams'],280)['location']
                         for _,t,_ in b.inputs()[::2])
        self.assertEqual(labels,dict(tray=158,basket=160,unconfirmed=2))

    def test_constant_location(self):
        rows = fake(self.tab)
        result,_ = card.analyze(rows,self.tab,self.groups)
        self.assertEqual(result['first']['distinct'],dict(distinct=320,answers={'false':320,'true':0,'INVALID':0},
                         scorable=318,correct=158,both_resolved_resets=158,both_correct=0,same_nonabstaining_answer=158))
        self.assertEqual(result['first']['location_scorable'],636)
        self.assertEqual(result['first']['location_correct'],316)
        self.assertEqual(result['required']['fixed_goal']['strict']['n'],57)
        self.assertEqual(result['required']['fixed_goal']['witnessed']['n'],127)
        self.assertEqual(result['required']['fixed_observation']['strict']['n'],127)
        self.assertEqual(result['required']['fixed_goal']['strict']['correct_strict'],0)
        self.assertEqual(len(result['by_group']),48)
        self.assertEqual(result['summary']['outcomes']['strict']['overall']['n'],640)
        self.assertEqual(sum(result['first_lost']['strict'].values()),640)

    def test_censoring_and_problem_order(self):
        rows = fake(self.tab,True)
        result,_ = card.analyze(rows,self.tab,self.groups)
        self.assertEqual(result['score']['total']['invalid_first'],640)
        self.assertEqual(result['first_lost']['strict']['finished'],0)
        self.assertEqual(result['first']['strict_with_two_wrong'],0)
        for invalid in (rows[1:],rows[16:]+rows[:16],rows[:16]*40):
            self.assertRaises(ValueError,card.analyze,invalid,self.tab,self.groups)
        rows[1]['events'][0]['calls'][0]['answer'] = 'true'
        self.assertRaises(ValueError,card.analyze,rows,self.tab,self.groups)

    def test_second_questions_do_not_pool(self):
        def call(i):
            return dict(packet=pin(i),prompt=pin('prompt'),question=pin(i),token_digest=pin('a'),
                        input_tokens=132,answer='false',local_ns=1)
        name = 'second_to_basket'
        x = {(i,name):call(i) for i in range(640)}
        y = deepcopy(x)
        del x[0,name],y[16,name],x[127,name],y[127,name]
        y[639,name] = call(640)
        report = card.aligned_calls(x,y,name)
        self.assertEqual(report['partition'],dict(only_small=1,only_large=1,neither_asked=1,
                                                    same_input=636,different_input=1))
        self.assertEqual(report['matched_service_ns'],[636,636])
        y[637,name]['token_digest'] = pin('b')
        self.assertRaises(ValueError,card.aligned_calls,x,y,name)
        self.assertRaises(ValueError,card.aligned_calls,{}, {},'location')

    def test_transitions(self):
        one,flags = card.analyze(fake(self.tab),self.tab,self.groups)
        grid = {(i,k):dict(packet=pin(i),prompt=pin(k),question=pin([i,k]),token_digest=pin(k),
                           input_tokens=1,answer='false',local_ns=10)
                for i in range(640) for k in ('location','intent','second_to_basket')}
        x,y = [(dict(one,participant=k),flags,grid) for k in ('2B','8B')]
        doc = card.comparison(x,y,self.groups)
        self.assertEqual(doc['changes']['location_correct']['n'],636)
        self.assertEqual(doc['changes']['strict']['n'],640)
        self.assertEqual(doc['changes']['strict']['gain'],0)
        self.assertEqual(doc['required_both_commands_and_completed']['fixed_goal']['strict']['n'],57)
        self.assertRaises(ValueError,card.comparison,y,x,self.groups)


if __name__=='__main__':
    unittest.main()
