from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import audit231 as audit
from audit231 import catalog as c


def sample():
    layers = [('original', c.base.Scene('living','milk','popcorn')),
              ('low',c.low.LowScene('coffee_table','milk','popcorn','basket')),
              ('shared',c.shared.Packing('coffee_table','milk','popcorn','basket')),
              ('sorting',c.sorting.SortingScene('coffee_table','milk','popcorn'))]
    out = []
    for name,scene in layers:
        for goal in (['ar-br'] if name=='shared' else c.BRANCHES):
            meta,text = scene.compile(0,goal)
            ref = dict(scene=scene.id,init=0,index=len(out),goal=goal,request=meta['request_id'],
                       seed=meta['seed'],semantic=meta['semantic_id'],start=meta['start_id'],
                       bddl=meta['bddl_sha256'],witness=c.base.sha(meta['request_id']),
                       replay='c'*64,trace='b'*64,end='e'*64)
            record,payload = c.compile_entry(name,ref)
            audit.inspect(record,payload,ref)
            out.append((record,payload))
    return out


class Catalog(unittest.TestCase):
    def setUp(self):
        self.entries = [d for d,_ in sample()]

    def test_actual_receivers(self):
        d = self.entries
        self.assertEqual(d[0]['task']['semantic_id'],d[2]['task']['semantic_id'])
        self.assertNotEqual(d[2]['task']['semantic_id'],d[5]['task']['semantic_id'])
        self.assertEqual(d[5]['task']['predicates'][0],['in','milk_1','wooden_tray_1_contain_region'])
        self.assertEqual(d[4]['task']['predicates'][1][-1],'basket_1_contain_region')

    def test_shared_start(self):
        out = c.summary(self.entries,'synthetic')
        self.assertEqual(out['total']['requests'],7)
        self.assertEqual(out['total']['graphs'],3)
        self.assertEqual(out['total']['semantics'],5)
        self.assertEqual(out['common_semantics']['original+low'],2)
        self.assertEqual(out['requests_per_start'],{'2':2,'3':1})

    def test_wrong_state(self):
        for k in ('end','trace'):
            rows = deepcopy(self.entries)
            rows[4]['evidence'][k] = '9'*64
            with self.assertRaises(ValueError):
                c.validate(rows)

    def test_drop_or_duplicate(self):
        for invalid in (self.entries[1:],self.entries+self.entries[:1],self.entries[::-1],self.entries[4:]):
            with self.assertRaises(ValueError):
                c.validate(invalid)

    def test_reparse_changed_goal(self):
        d,text = sample()[5]
        m = d['task']
        ref = dict(d['evidence'],seed=m['seed'],scene=m['scene_id'],start=m['start_id'],request=m['request_id'],
                   init=m['init'],goal=m['goal'],bddl=m['bddl_sha256'],semantic=m['semantic_id'])
        altered = text.replace('wooden_tray_1_contain_region','basket_1_contain_region')
        ref['bddl'] = m['bddl_sha256'] = c.base.sha(altered)
        with self.assertRaises(ValueError):
            audit.inspect(d,altered,ref)

    def test_output_is_exclusive_and_complete(self):
        result = c.summary(self.entries,'synthetic')
        with TemporaryDirectory() as root, patch.object(c,'catalog',return_value=(result,sample())):
            out = Path(root)/'bank'
            self.assertEqual(c.export(out),result)
            with self.assertRaises(FileExistsError):
                c.export(out)
            extra = out/'extra'
            extra.write_bytes(b'')
            with self.assertRaises(ValueError):
                c.verify(out)
            extra.unlink()
            (out/'0001/episode.bddl').write_bytes((out/'0000/episode.bddl').read_bytes())
            with self.assertRaises(ValueError):
                c.verify(out)
