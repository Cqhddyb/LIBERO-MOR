from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import run134 as r
import card134 as card
import gzip
import json


class Tests(unittest.TestCase):
    def test_cross(self):
        doc = r.locked()
        self.assertEqual(len(doc['schedule']),40)
        self.assertEqual(len(doc['jobs']),12)
        self.assertEqual(len(set(k for row in doc['schedule'] for k in row['inputs'].values())),34)
        for row in doc['schedule']:
            self.assertEqual(row['paths']['both'],row['parent'])
            self.assertEqual(row['paths']['both'],row['paths']['front'])
            self.assertEqual(row['paths']['wrist'],row['paths']['gray'])
        self.assertEqual({i['choice'] for i in doc['jobs']},{'PUDDING'})

    def test_same_action_not_same_parent(self):
        panel,missing = r.paths.plan('abc',[(k,dict(a='L',b='R',c='R')) for k in ('first','second')])
        self.assertEqual(len(missing),2)
        self.assertEqual(panel['first']['b'],panel['first']['c'])
        self.assertNotEqual(panel['first']['b'],panel['second']['c'])

    def test_bad_cells(self):
        for rows in ([('p',dict(a='x'))],[('p',dict(a='x',b=None))],[('p',dict(a='x',b='y'))]*2):
            with self.assertRaises(ValueError):
                r.paths.plan('ab',rows)

    def test_no_null_verdict(self):
        t = r.paths.transitions([(True,False),(True,True),(False,True),(False,True)])
        self.assertEqual(t,dict(both_failed=0,preserved=1,lost=1,gained=2))
        with self.assertRaises(ValueError):
            r.paths.transitions([(False,None)])

    def test_different_history(self):
        item = r.parents()[1][8]
        q = item['queries'][1]
        d = deepcopy(item['row']['online']['decisions'][1])
        reply = q['reply']
        k = r.e.identity(d['rgb'],q['prompt'])
        d['reply'] = r.action(reply['query'],[k],reply['choice'],reply['vector'])
        self.assertEqual(r.check_call(r.room.PLAN[8],1,['CHEESE'],d,q),k)
        with self.assertRaises(ValueError):
            r.check_call(r.room.PLAN[8],1,['PUDDING'],d,q)
        d['rgb'].reverse()
        with self.assertRaises(ValueError):
            r.check_call(r.room.PLAN[8],1,['CHEESE'],d,q)

    def test_no_parent_substitution(self):
        spec = r.locked()
        item = deepcopy(r.parents()[1][8])
        item = {k:item[k] for k in ('row','control','gate')}
        item.update(key=spec['jobs'][0]['key'],calls=[{}]*3)
        with self.assertRaisesRegex(ValueError,'first action'):
            r.validate(spec['jobs'][0],item,{})

    def test_four_views_two_path_sets(self):
        report = card.check()
        g = report['transfer']
        self.assertEqual(g['both']['paths'],g['front']['paths'])
        self.assertEqual(g['wrist']['paths'],g['gray']['paths'])
        self.assertNotEqual(g['both']['paths'],g['wrist']['paths'])
        self.assertEqual(report['fresh_calls']+report['reused_later_calls'],36)
        self.assertEqual(report['new_autonomous_episodes'],0)

    def test_no_duplicate_inference(self):
        records = json.loads(gzip.decompress((r.HERE/'paths.json.gz').read_bytes()))['records']
        spec,cache = r.locked(),r.parents()[-1].copy()
        r.validate(spec['jobs'][0],records[0],cache)
        reused = records[1]['calls'][0]
        reused['fresh'] = cache[reused['input']]
        with self.assertRaisesRegex(ValueError,'reissued'):
            r.validate(spec['jobs'][1],records[1],cache)

    def test_no_relabel(self):
        rec = json.loads(gzip.decompress((r.HERE/'paths.json.gz').read_bytes()))['records'][0]
        rec['row']['goal'] = 'br'
        with self.assertRaisesRegex(ValueError,'goal'):
            r.validate(r.locked()['jobs'][0],rec,{})

    def test_stop_on_pending(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            (root/'00.pending').touch()
            with self.assertRaisesRegex(ValueError,'unresolved'):
                r.load(root,r.locked())


if __name__=='__main__':
    unittest.main()
