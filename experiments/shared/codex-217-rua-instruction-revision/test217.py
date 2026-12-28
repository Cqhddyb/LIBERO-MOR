import sys
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import card217 as card
from card217 import api, pin


def answers(plan,choice):
    p = pin(plan)
    return dict(plan=p,rows=[dict(plan=p,index=i,question=x['key'],wait_ns=42,answer=choice(x))
                             for i,x in enumerate(plan['cells'])])


def correct(x):
    return 'B' if (x['intent']=='stop')!=x['swapped'] else 'A'


class TestRevision(unittest.TestCase):
    def test_design(self):
        self.assertEqual(pin(card.locked()),'36a1bef86fd9fa6b313c897a1a39cf7c31032334b6a5f9bdf19853120086f83d')
        for split,count in (('pilot',32),('rest',64),('full',96)):
            plan = api.panel(split)
            self.assertEqual(len(plan['cells']),count)
            for x in plan['cells']:
                self.assertNotIn(x['key'],x['text'])
                self.assertEqual('away from' in x['text'].split('User update')[0],x['sign']==1)
                self.assertEqual('Revision 1:' in x['text'],x['mode'] in ('ordered','late'))

    def test_rule_without_labels(self):
        plan = api.panel()
        def oracle(x):
            lines = x['text'].splitlines()
            if 'Revision 2:' in x['text']:
                stop = 'leave it' in next(s for s in lines if s.startswith('Revision 2:'))
            elif lines[3].startswith('If '):
                stop = ('away from' in lines[3])!=('away from' in lines[1])
            else:
                stop = 'leave it' in lines[3]
            return ' a ' if ('Withdraw now' in lines[-3])==stop else 'B'
        result = api.summarize(api.decisions(plan,answers(plan,oracle)))
        self.assertEqual(result['delivery_order']['both'],24)
        self.assertEqual(result['conditional_both_directions'],dict(correct=12,pairs=12))
        for f in result['per_mode'].values():
            self.assertEqual((f['all_four'],f['menu_changes'],f['correct']),(6,0,24))

    def test_last_message(self):
        plan = api.panel()
        r = answers(plan,lambda x:correct(x) if x['mode']!='late' else ('A' if correct(x)=='B' else 'B'))
        self.assertEqual(api.summarize(api.decisions(plan,r))['delivery_order']['ordered_only'],24)

    def test_invalid_retained(self):
        plan = api.panel()
        r = answers(plan,lambda x:'A and B')
        result = api.summarize(api.decisions(plan,r))
        for f in result['per_mode'].values():
            self.assertEqual((f['valid'],f['correct'],f['valid_pairs']),(0,0,0))

    def test_real_transport_schema(self):
        with TemporaryDirectory() as root:
            out = Path(root)/'results'
            plan = api.panel()
            worker = [sys.executable,'-I','-S','-B',str(card.HERE/'example217.py')]
            result = api.dispatch(plan,pin(plan),out,worker)
            self.assertEqual(result,api.load(out/'answers.json'))
            self.assertEqual(len(list(out.glob('*.sent'))),96)
            x = api.summarize(api.decisions(plan,result))
            for f in x['per_mode'].values():
                self.assertEqual((f['correct'],f['menu_changes'],f['all_four']),(12,12,0))
            with self.assertRaises(FileExistsError):
                api.dispatch(plan,pin(plan),out,worker)

    def test_refuse_partial(self):
        plan = api.panel('pilot')
        r = answers(plan,correct)
        for bad in (dict(r,rows=r['rows'][1:]),dict(r,rows=r['rows'][::-1]),dict(r,plan='x')):
            with self.assertRaises(ValueError):
                api.decisions(plan,bad)
        r['rows'][0]['wait_ns'] = False
        with self.assertRaises(ValueError):
            api.decisions(plan,r)

    def test_pilot(self):
        docs = card.read(card.HERE/'pilot.json')
        self.assertEqual(pin(docs),'d214e9fd20c53f0a933607a86153af5c19470ac5535aadfe5235d72cea8a2e11')
        report = card.recount(docs)
        self.assertEqual(pin(report),'7c40d0490b99e2c3196f0538ea1e366cc719344d603444231906355b8004ade3')
        with self.assertRaises(ValueError):
            card.recount({'2b':docs['2b']})
        with self.assertRaises(ValueError):
            card.verify('8b','pilot',docs['2b'])
        docs['8b']['answers']['rows'][0]['wait_ns'] = 1
        with self.assertRaises(ValueError):
            card.recount(docs)

    def test_reject_changed_reply(self):
        data = card.read(card.HERE/'pilot.json')['2b']
        data['answers']['rows'][1]['answer'] = 'INVALID'
        with self.assertRaises(ValueError):
            card.verify('2b','pilot',data)

    def test_just_move_messages(self):
        for sign in (-1,1):
            for intent in api.INTENTS:
                text = [api.question('test',sign,mode,intent,True).splitlines() for mode in ('ordered','late')]
                text[1][3:5] = text[1][3:5][::-1]
                self.assertEqual(*text)


if __name__=='__main__':
    unittest.main()
