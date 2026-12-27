from copy import deepcopy
import unittest

import exam164 as x
from exam164 import p


def answers(f):
    return {k:f(r) for k,r in p.frozen()[0]['inputs'].items()}


def constant(action):
    def rule(r):
        return p.NAMES[action] if r['mode']=='name' else 'AB'[p.order(r['first']).index(action)]
    return rule


class Menu(unittest.TestCase):
    def test_constant(self):
        for action in p.ACTIONS:
            r=p.score(answers(constant(action)))['transfer']
            self.assertEqual(r['paired']['action_changed'],0)
            for k in p.MODES:
                self.assertEqual((r[k]['single']['n'],r[k]['all_four']['n']),(32,0))

    def test_always_first(self):
        r=p.score(answers(lambda v:constant(v['first'])(v)))['transfer']
        for k in p.MODES:
            self.assertEqual(r[k]['both_orders']['n'],0)
            self.assertEqual(r[k]['first_listed'],64)

    def test_read_instruction(self):
        r=p.score(answers(lambda v:constant('direct' if v['intent']=='release' else 'delegate')(v)))
        self.assertEqual((r['transfer']['paired']['all_eight'],r['dev']['paired']['all_eight']),(16,4))

    def test_format_change(self):
        r=p.score(answers(lambda v:constant('delegate' if v['mode']=='button' else 'direct')(v)))['transfer']
        self.assertEqual(r['paired']['action_changed'],64)
        self.assertEqual((r['paired']['name_only'],r['paired']['button_only']),(32,32))

    def test_wrong_reply_type(self):
        self.assertEqual(p.parse('button',' RETRY '),'INVALID')
        self.assertEqual(p.parse('name','A'),'INVALID')
        self.assertEqual(p.parse('name',' retry '),'RETRY')
        doc=answers(lambda r:'INVALID')
        self.assertEqual(p.score(doc)['transfer']['paired']['any_invalid'],64)
        doc.pop(next(iter(doc)))
        with self.assertRaises(ValueError):
            p.score(doc)

    def test_only_last_line_differs(self):
        spec,texts=p.frozen()
        self.assertEqual(len(set(x.keys('all'))),160)
        for row in spec['rows']:
            for intent in p.INTENTS:
                for first in p.ACTIONS:
                    a,b=[row['refs'][intent][first][k] for k in p.MODES]
                    self.assertEqual(texts[a].rsplit('\n',1)[0],texts[b].rsplit('\n',1)[0])
                    self.assertEqual(spec['inputs'][a]['rgb'],spec['inputs'][b]['rgb'])

    def test_bad_rows(self):
        rows=[dict(question=k,packet='ab'*32,word='INVALID',answer='INVALID',wait_ns=10) for k in x.keys('pilot')]
        x.validate_rows(rows,'pilot')
        for field,value in [('wait_ns',True),('answer','A'),('question',rows[1]['question'])]:
            bad=deepcopy(rows);bad[0][field]=value
            with self.assertRaises(ValueError):
                x.validate_rows(bad,'pilot')
        with self.assertRaises(ValueError):
            x.validate_rows(rows[:-1],'pilot')
