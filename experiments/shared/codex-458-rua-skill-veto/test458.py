from copy import deepcopy
from pathlib import Path
import sys
import unittest
from tempfile import TemporaryDirectory

sys.path.insert(0,str(Path(__file__).resolve().parent))
import score458 as s
from score458 import audit, veto, pin


def examples():
    # The raw policy always approves. The second uses the same correct action under both offers.
    return [dict(start=7, role=3, state=k, strict={'H':k=='H','L':k=='L'}, advice=k=='H',
                 answers=dict(raw={'H':True,'L':True},advised={'H':k=='H','L':k=='L'})) for k in 'HL']


class Selection(unittest.TestCase):
    def test_degenerate_branches(self):
        rows = examples()
        rows[0]['strict'] = dict(H=True,L=True)
        rows[1]['strict'] = dict(H=False,L=False)
        y = veto.compare(rows)['summary']
        for d in y['modes'].values():
            self.assertEqual([d[k] for k in ('at_risk','rescuable','rescued','harmed','both','neither')],
                             [0,0,0,0,2,2])
        self.assertEqual(y['tool_wrong']['n']+y['tool_right']['n'],0)

    def test_same_score_different_errors(self):
        ref = veto.compare(examples())['summary']['controls']
        self.assertEqual({k:ref[k]['strict_lookup'] for k in veto.CONTROLS[:-1]},dict.fromkeys(veto.CONTROLS[:-1],2))
        self.assertEqual([ref[k]['rescued'] for k in veto.CONTROLS],[0,2,1,1,2])
        self.assertEqual([ref[k]['harmed'] for k in veto.CONTROLS],[0,2,1,1,0])
        self.assertEqual([ref[k]['both_proposals'] for k in veto.CONTROLS],[0,0,1,1,2])
        self.assertEqual([ref[k]['all_four'] for k in veto.CONTROLS],[0,0,0,0,1])

    def test_proposal_change_is_not_an_action_change(self):
        x = veto.compare(examples())['summary']
        self.assertEqual(x['modes']['raw']['action_changes'],2)
        self.assertEqual(x['modes']['advised']['action_changes'],0)
        self.assertEqual(x['modes']['advised']['approval_pairs'],dict(AA=0,AV=1,VA=1,VV=0))
        self.assertEqual((x['add_advice']['gained'], x['add_advice']['lost']),(2,0))
        self.assertEqual(x['tool_wrong']['n'],0)

    def test_wrong_tool_and_unhelpful_switch(self):
        rows = examples()
        rows[0]['advice'] = False
        rows[0]['answers']['advised'] = dict(H=False,L=True)
        x = veto.compare(rows)['summary']
        self.assertEqual((x['tool_wrong']['n'],x['tool_wrong']['lost'],x['tool_wrong']['advised_agree']),(2,1,2))
        self.assertEqual(x['modes']['advised']['all_four'],0)

    def test_bad_answer_or_pair(self):
        x = examples()
        for bad in ([],x[:1],x+x,x[::-1]+x[:1]):
            self.assertRaises(ValueError,veto.compare,bad)
        x[0]['answers']['advised']['H'] = 1
        self.assertRaises(ValueError,veto.compare,x)
        self.assertRaises(ValueError,veto.decide,0,True,True,True)

    def test_question_reveals_only_proposal_and_optional_advice(self):
        q = veto.question('Lift it',True)
        self.assertEqual(q.replace('proposal: HOLD.','proposal: OPEN.'),veto.question('Lift it',False))
        self.assertNotIn('recommendation',q)
        self.assertEqual(veto.question('Lift it',False,True).count('recommendation'),1)
        self.assertRaises(ValueError,veto.question,'Lift it\nRole: 3',False)

    def test_duplicate_ledger_field(self):
        with TemporaryDirectory() as d:
            f = Path(d)/'ledger'
            f.write_bytes(b'{"answers":{"k":true,"k":false}}')
            self.assertRaises(ValueError,veto.load_ledger,f)


class Frozen(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = audit.verify()
        cls.actor = '1'*64
        cls.book = dict(plan=s.PLAN,actor=cls.actor,answers={j['header']:True for j in cls.data[3]})

    def test_constant_approval(self):
        x = s.external(self.data,self.book,self.actor,pin(self.book))['summary']
        self.assertEqual((x['starts'],x['requests'],x['points']),(4,16,32))
        self.assertEqual(x['controls']['approve_all'],x['modes']['raw'])
        self.assertEqual(x['controls']['follow_tool']['strict_lookup'],62)
        self.assertEqual(x['tool_wrong']['n'],2)
        self.assertEqual(x['modes']['raw']['strict_lookup'],32)
        self.assertEqual(x['modes']['raw']['both_proposals'],0)

    def test_external_does_not_inherit_results(self):
        self.assertRaises(ValueError,s.external,self.data,self.book,self.actor,'0'*64)
        self.assertRaises(ValueError,s.external,self.data,self.book,'0'*64,pin(self.book))
        for change in ('delete','wrong','number'):
            book = deepcopy(self.book)
            key = next(iter(book['answers']))
            if change=='number':
                book['answers'][key]=1
            else:
                del book['answers'][key]
                if change=='wrong':
                    book['answers']['a'*64]=False
            self.assertRaises(ValueError,s.external,self.data,book,self.actor,pin(book))

    def test_opposite_proposals_under_both_conditions(self):
        values = list(audit.queries(self.data[2]))
        for i in range(0,len(values),4):
            a,b,c,d = values[i:i+4]
            self.assertEqual(len({tuple(j['images']) for j in (a,b,c,d)}),1)
            self.assertEqual(a['text'].replace('proposal: HOLD.','proposal: OPEN.'),c['text'])
            self.assertEqual(b['text'].replace('proposal: HOLD.','proposal: OPEN.'),d['text'])


if __name__=='__main__':
    unittest.main()
