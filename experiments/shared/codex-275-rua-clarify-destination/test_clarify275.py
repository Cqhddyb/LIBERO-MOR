"""Label-isolation and adversarial host tests. These are controls, not model scores."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import exam275 as e
from exam275 import policy as p, tree

PROTOCOL = '5c4e7fd76529dc549c356692b1c2aeffbb5936388ea8c146912da0f13190a4e1'
PEER = '128f7654d05cb119f0344f57abab670e9ba186e7db31f6b840419ca8818b7ccc'


def read_back(stage,key,text,rgb):
    if stage==1:
        if p.UNCLEAR in text:
            return 'ASK'
        return ('PLATE' if ('on the plate.' in text) != ('Correction:' in text) else 'BASKET')
    if stage==4:
        return 'PLATE' if p.CLUE.format('plate') in text else 'BASKET'
    return {2:'RETRACT',3:'FAILED'}[stage]


def control_ledger():
    calls,receipts = [],[]
    def callback(stage,key,text,rgb):
        word = read_back(stage,key,text,rgb)
        row = dict(question=key,answer=word,packet='a'*64)
        calls.append(dict(row,stage=stage,prompt=e.sha(text.encode()),input_tokens=2,tokens=1,
                          local_ns=2,response='a'*64))
        receipts.append(dict(row,wait_ns=3))
        return word
    e.walk('dev',callback)
    gate = e.skill.read(e.HERE.parent/'codex-235-rua-tool-order-balance'/'8b-gate.json')['gate']
    return dict(protocol=PROTOCOL,roster=e.old.ROSTER,split='dev',gate=dict(gate,profile=e.worker.profile()),
                calls=calls,receipts=receipts)


class Clarify(unittest.TestCase):
    def test_protocol(self):
        self.assertEqual(e.locked(),PROTOCOL)
        self.assertEqual(e.pin(e.worker.profile()),PEER)
        self.assertEqual(len(e.picks()),10)
        self.assertEqual(e.plan()['max_distinct'],dict(dev=182,transfer=728))

    def test_equivalent_images_and_history(self):
        bank = e.old.bank()
        for case in p.cases('transfer')[::4]:
            others = [x for x in p.cases('transfer') if x.init==case.init and x.item==case.item]
            item = e.picks()[bank.question(case,[])[0]]
            self.assertEqual(len({bank.question(x,[])[0] for x in others}),1)
            for clear,resolved in ((False,False),(False,True),(True,False),(True,True)):
                turns = [p.message(bank,x,[item],clear,resolved) for x in others]
                self.assertEqual(len({q[1] for q in turns}),2 if clear or resolved else 1)
                self.assertEqual(turns[0],turns[1]); self.assertEqual(turns[2],turns[3])
                for stage,k,text,rgb in turns:
                    self.assertEqual(stage,4 if resolved else 1)
                    self.assertEqual('User clarification:' in text,resolved)
                    self.assertEqual(p.UNCLEAR in text,not clear)
                    self.assertEqual(rgb,bank.question(case,[item])[2])

    def test_selective_policy_and_ask_dedup(self):
        for split in ('dev','transfer'):
            calls = []
            def resolve(*question):
                calls.append(question[1]); return read_back(*question)
            rows,answers = e.route(split,resolve)
            self.assertEqual(calls,list(answers))
            self.assertEqual(rows,e.transcript(split,answers))
            for i,case in enumerate(p.cases(split)):
                a,b,c = rows[i*3:i*3+3]
                self.assertEqual((a['first'],b['first'],c['first']),(p.destination(case),'ASK',None))
                self.assertEqual(b['refs'][1:],c['refs'])
                for row in (a,b,c):
                    self.assertEqual(row['history'][1],p.destination(case))
            with self.assertRaises(ValueError):
                e.transcript(split,dict(answers,unreachable='INVALID'))

    def test_fixed_guess_never_gets_intent_even_at_report(self):
        for action in ('PLATE','BASKET','INVALID'):
            rows,_ = e.route('dev',lambda s,*q:action if s==1 else read_back(s,*q))
            for i in (1,4,13,16):
                self.assertEqual(rows[i]['refs'],rows[i+6]['refs'])
                self.assertEqual(rows[i]['history'],rows[i+6]['history'])
                self.assertEqual(len(rows[i]['refs']),1 if action=='INVALID' else 3)
            rows[7]['refs'][-1] = 'leaked'
            with self.assertRaises(ValueError):
                p.validate(rows,'dev')

    def test_ask_all_and_no_second_question(self):
        rows,_ = e.route('dev',lambda s,*q:'ASK' if s==1 else read_back(s,*q))
        self.assertEqual([r['first'] for r in rows],['ASK','ASK',None]*8)
        with self.assertRaises(ValueError):
            e.route('dev',lambda *q:'ASK')
        rows,_ = e.route('dev',lambda s,*q:'INVALID' if s==4 else read_back(s,*q))
        self.assertTrue(all(len(r['history'])==2 for r in rows if r['mode']!='clear'))

    def test_wrong_menu(self):
        c = p.cases('dev')[0]
        for resolved in (True,False):
            stage,k,t,rgb = p.message(e.old.bank(),c,['CHEESE'],False,resolved)
            payload = lambda s:tree.payload(s,bytes(2*e.worker.core.SIZE))[:-1]
            self.assertEqual(e.worker.unpack(payload(t))[0],stage)
            with self.assertRaises(ValueError):
                e.worker.unpack(payload(t.replace(p.AFTER,p.ASK) if resolved else t.replace(p.ASK,p.AFTER)))

    def test_bad_receipts(self):
        good = control_ledger()
        self.assertEqual(e.verify(good),e.walk('dev',read_back))
        for test in ('missing','extra','repeated','prior','unbound','meter','worker','gate'):
            bad = deepcopy(good); calls = bad['calls']; host = bad['receipts']; prior = ()
            if test=='missing':
                calls.pop(); host.pop()
            if test=='extra':
                calls.append(calls[0]); host.append(host[0])
            if test=='repeated':
                calls[1] = calls[0]; host[1] = host[0]
            if test=='prior': prior = {calls[0]['question']:'PLATE'}
            if test=='unbound': host[0]['packet'] = '0'*64
            if test=='meter': host[0]['wait_ns'] = 1
            if test=='worker': bad['gate']['profile']['device'] = 'other'
            if test=='gate': bad['gate']['checks'][0]['response'] = '1'*64
            with self.subTest(test=test),self.assertRaises(ValueError):
                e.verify(bad,prior)


if __name__=='__main__':
    unittest.main()
