import copy
import json
from pathlib import Path
import subprocess
import sys
import unittest

import card219 as c
from card219 import bank as b


class Selector(unittest.TestCase):
    def test_registry(self):
        cells = b.cells()
        self.assertEqual(len(cells),128)
        self.assertEqual(len({r['question'] for r in cells}),128)
        self.assertEqual(len({tuple(r['views']) for r in cells}),64)
        self.assertEqual(len(b.roster()['rows']),64)
        self.assertEqual({r['prefix'][0] for r in b.roster()['rows']},{150})

    def test_fixed(self):
        f = c.constant()
        self.assertEqual(f['decisions'],{'correct':64,'valid':128,'n':128})
        self.assertTrue(all(not r['correct'] for r in f['paired'].values()))
        self.assertFalse(f['live_execution'])

    def test_unknown(self):
        rows = [dict(question=r['question'],packet=r['packet'],answer='bad') for r in b.cells()]
        self.assertEqual(b.score(rows)['decisions']['valid'],0)
        with self.assertRaises(ValueError):
            b.score(rows[1:])
        with self.assertRaises(ValueError):
            b.score(rows[::-1])
        rows[0]['packet'] = rows[-1]['packet']
        with self.assertRaises(ValueError):
            b.score(rows)

    def test_pair(self):
        with self.assertRaises(ValueError):
            b.pair(b'x'*b.SIZE)
        with self.assertRaises(ValueError):
            b.describe([b'x'*b.SIZE]*2,0)
        with self.assertRaises(ValueError):
            b.evidence(b.roster()['rows'][0],b'x'*b.SIZE+b'y'*b.SIZE)

    def test_pilot_match(self):
        records = [dict(trial=j,inputs=[b.observed()[j['index'],w] for w in (0,1)]) for j in b.roster()['rows'][:8]]
        doc = dict(plan=b.commitment(),records=copy.deepcopy(records))
        self.assertEqual(b.validate(doc,True),b.pin(doc))
        with self.assertRaises(ValueError):
            b.validate(doc,False)
        doc['records'][0]['inputs'].reverse()
        with self.assertRaises(ValueError):
            b.validate(doc,True)

    def test_example(self):
        v,buf = b.describe([b'x'*b.SIZE,b'y'*b.SIZE],0)
        actual = subprocess.check_output([sys.executable,'-I','-S',str(c.HERE/'example219.py')],input=buf+b'\n')
        self.assertEqual(b.wire.parse_reply(actual,v['question']),'CONTINUE')
        self.assertEqual(set(json.loads(buf)),{'text','rgb'})

    def test_completed(self):
        card = c.check()
        self.assertEqual((card['prefixes'],card['ticks'],card['new_model_calls']),(64,9600,0))
        self.assertEqual(card['selector_fixture'],card['existing_responses'])

    def test_recount(self):
        self.assertEqual(c.replay()['paired'],b.source.verify()['crossed'])


if __name__=='__main__':
    unittest.main()
