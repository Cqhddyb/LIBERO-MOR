"""Input-only rejection tests. No policy outcomes."""
from copy import deepcopy
import json
from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[2]/'scripts'))
import vla_diag_core_exposure as x


class Screen(unittest.TestCase):
    def setUp(self):
        self.proof = json.loads((HERE/'A0D0.json').read_bytes())
        self.tr = self.proof['training']
        self.geometry = {r['id']:r['geometry_sha256'] for r in self.proof['requests']}
        self.identity = dict(name=self.tr['model'],revision=self.tr['weights'],uses_language=True)
        self.starts = [x.digest(['demo',i]) for i in range(len(self.tr['samples']))]

    def enroll(self):
        return x.prepare(self.tr,self.identity,self.geometry,self.starts)

    def test_orient_and_keep_neither(self):
        doc = self.enroll()
        self.assertEqual(doc,self.proof)
        result = x.screen(doc,x.digest(doc),self.identity,self.geometry)
        self.assertEqual(result['counts'],{x.MIXED:40,x.NEITHER:10})
        self.assertEqual([p['control_target'] for p in doc['pairs'][::10]],
                         ['bbq_sauce','bbq_sauce','alphabet_soup','bbq_sauce','milk'])

    def test_no_training_overlap_by_hash(self):
        self.starts[0] = next(iter(self.geometry.values()))
        self.assertRaises(ValueError,self.enroll)

    def test_no_training_overlap_by_id(self):
        self.tr['samples'][0]['example'].update(source='1',start='0')
        self.assertRaises(ValueError,self.enroll)

    def test_no_geometry_reuse(self):
        a,b = self.proof['pairs'][:2]
        for k in ('control','candidate'):
            self.geometry[a[k]] = self.geometry[b[k]]
        self.assertRaises(ValueError,self.enroll)

    def test_same_cardinality_different_geometry(self):
        a,b = self.proof['pairs'][:2]
        u,v = a['control'],b['control']
        self.geometry[u],self.geometry[v] = self.geometry[v],self.geometry[u]
        self.assertRaises(ValueError,self.enroll)

    def test_missing_start_or_request(self):
        item = self.starts.pop()
        self.assertRaises(ValueError,self.enroll)
        self.starts.append(item)
        self.geometry.popitem()
        self.assertRaises(ValueError,self.enroll)

    def test_coverage_requires_complete_stream(self):
        self.tr['complete'] = False
        self.assertRaises(ValueError,self.enroll)
        self.tr['complete'] = True
        self.tr['samples'][0]['count'] -= 1
        self.assertRaises(ValueError,self.enroll)

    def test_alias_not_holdout(self):
        self.tr['samples'][0]['example']['target'] = 'alphabet soup'
        self.assertRaises(ValueError,self.enroll)

    def test_both_seen_never_mixed(self):
        self.tr['samples'][0]['example']['target'] = 'chocolate_pudding'
        doc = self.enroll()
        result = x.screen(doc,x.digest(doc),self.identity,self.geometry)
        self.assertEqual(result['counts'],{'both_supervised':20,x.MIXED:20,x.NEITHER:10})

    def test_different_stage_or_modality(self):
        for k,v in (('name','other'),('revision',x.digest('other')),('uses_language',False)):
            with self.subTest(k=k):
                prev,self.identity[k] = self.identity[k],v
                self.assertRaises(ValueError,self.enroll)
                self.identity[k] = prev

    def test_reordered_or_rehashed(self):
        doc = deepcopy(self.proof)
        doc['pairs'].reverse()
        for pin in (x.digest(self.proof),x.digest(doc)):
            self.assertRaises(ValueError,x.screen,doc,pin,self.identity,self.geometry)
