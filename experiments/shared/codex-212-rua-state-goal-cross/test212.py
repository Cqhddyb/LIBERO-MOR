from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import card212 as c
from card212 import api, worker


class Cross(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.record,cls.qs = c.frozen()
        cls.manifest = c.manifest()
        cls.pin,_,cls.grid,cls.gray = api.register(cls.manifest)

    def rows(self,choices=None):
        return [dict(question=k,packet=v,answer=(choices or {}).get(k,'ACCEPT'),wait_ns=1)
                for k,v in self.record['packets'].items()]

    def grade(self,rows):
        return api.score(self.manifest,rows,self.record['packets'])

    def test_deduplicate(self):
        plan = self.record['plan']
        self.assertEqual(c.sha(c.encode(self.record)),'f89211821470d80944a523574efd1e05bc54404ae8561d74896cd798051d8871')
        self.assertEqual([len(plan[k]) for k in ('pilot','rest')],[28,60])
        self.assertFalse(set(plan['pilot'])&set(plan['rest']))
        self.assertEqual(len(set(self.gray.values())),8)
        for cell,key in self.grid['geometry'].items():
            other = self.grid['native'][cell]
            self.assertEqual(key!=other,bool(cell.state))
            self.assertEqual(self.qs[key]['text'],self.qs[other]['text'])
            self.assertEqual(self.qs[other]['rgb'],self.qs[self.grid['legend'][cell]]['rgb'])
            self.assertEqual(set(self.qs[key]),{'rgb','text'})

    def test_constant_is_chance_not_robust(self):
        doc = self.grade(self.rows()[::-1])
        for s in doc['modes'].values():
            self.assertEqual((s['correct'],s['cells'],s['all_eight'],s['state_pairs'],s['goal_pairs']),(16,32,0,0,0))
        self.assertEqual(doc['visibility']['changed_replies'],0)
        self.assertEqual(doc['visibility']['different_inputs'],16)

    def test_all_and_harm(self):
        choices = {k:cell.target() for grid in self.grid.values() for cell,k in grid.items()}
        perfect = self.grade(self.rows(choices))
        self.assertEqual(perfect['modes']['legend']['all_eight'],4)
        cell = api.Cell(0,1,1,1)
        choices[self.grid['native'][cell]] = 'REJECT'
        doc = self.grade(self.rows(choices))
        self.assertEqual(doc['visibility']['spoiled'],1)
        self.assertEqual(doc['documentation']['rescued'],1)
        self.assertEqual(doc['modes']['native']['all_eight'],3)
        self.assertEqual(doc['modes']['native']['menu_flips'],1)
        self.assertEqual(doc['modes']['native']['goal_pairs'],15)
        self.assertEqual(doc['modes']['native']['state_pairs'],15)
        choices[self.grid['native'][cell]] = 'INVALID'
        self.assertEqual(self.grade(self.rows(choices))['modes']['native']['invalid'],1)

    def test_no_label_or_camera_shortcut(self):
        for field,value in [('indicator',None),('window','-'*10),('contacts','1'*10),('tick',559),
                            ('prefix','0'*64),('debug',True),('native',[api.base.GRAY_PIN]*2)]:
            doc = deepcopy(self.manifest)
            doc['pairs'][0][0][field] = value
            self.assertRaises(ValueError,api.register,doc)
        doc = deepcopy(self.manifest)
        doc['pairs'].append(doc['pairs'][0])
        self.assertRaises(ValueError,api.register,doc)
        doc = deepcopy(self.manifest)
        doc['pairs'][0][1]['native'][0]='1'*64
        self.assertRaises(ValueError,api.register,doc)

    def test_missing_or_changed(self):
        rows = self.rows()
        self.assertRaises(ValueError,self.grade,rows[:-1])
        self.assertRaises(ValueError,self.grade,rows[1:]+[rows[1]])
        for key,val in [('packet','0'*64),('answer','Yes'),('wait_ns',False)]:
            self.assertRaises(ValueError,self.grade,rows[:-1]+[{**rows[-1],key:val}])

    def test_own_files_and_wire(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            doc = deepcopy(self.manifest)
            doc['pairs'] = [doc['pairs'][0]]
            data = {}
            for r in doc['pairs'][0]:
                for m in ('geometry','native'):
                    for j,h in enumerate(r[m]):
                        if h not in data:
                            raw = bytes([len(data)])*api.api.SIZE
                            data[h] = c.sha(raw)
                            (root/(data[h]+'.rgb')).write_bytes(raw)
                        r[m][j] = data[h]
            c.save(root/'pairs.json',doc)
            pin,_,qs,pixels,packets = api.prepare(root)
            self.assertNotEqual(pin,self.pin)
            self.assertRaises(ValueError,api.prepare,root,self.pin)
            for k,q in qs.items():
                raw = api.api.payload(q,pixels)[:-1]
                self.assertEqual(set(json.loads(raw)),{'text','rgb'})
                self.assertEqual(worker.unpack(raw)[:3],(2,k,q['text']))
                self.assertEqual(packets[k],c.sha(raw))
            self.assertRaises(ValueError,worker.unpack,api.encode(dict(json.loads(raw),answer='ACCEPT')))
            (root/(next(iter(data.values()))+'.rgb')).write_bytes(b'')
            self.assertRaises(ValueError,api.prepare,root,pin)

    def test_gate_cannot_use_other_model(self):
        self.assertRaises(ValueError,c.pilot,{'2b':{}})
        for m in c.MODELS:
            other = '2b' if m=='8b' else '8b'
            changed = dict(pin=c.sha(c.encode(self.record)),gate=dict(profile=worker.profile(other),checks=[{},{}]),
                           rows=[],calls=[])
            self.assertRaises(ValueError,c.verify,m,'pilot',changed)

    def test_bound_pilot_cannot_swap_workers_or_requests(self):
        first = c.read(c.HERE/'pilot.json')
        self.assertEqual(c.sha(c.encode(first)),'e24285f8dae574c03901399d9727e21979230d90d0de143bbd82f112acde7eb2')
        self.assertEqual(set(c.pilot(first)),set(c.MODELS))
        self.assertRaises(ValueError,c.pilot,{'2b':first['8b'],'8b':first['2b']})
        for key,bad in [('answer','INVALID'),('packet','3'*64),('tokens',13),('local_ns',False)]:
            changed = deepcopy(first)
            changed['8b']['calls'][0][key] = bad
            self.assertRaises(ValueError,c.pilot,changed)
        changed = deepcopy(first)
        changed['2b']['rows'].reverse()
        self.assertRaises(ValueError,c.pilot,changed)
        self.assertRaises(ValueError,c.recount,first,first)

    def test_separate_error_directions_and_keep_original_totals(self):
        import directions212 as detail
        d = detail.recount()
        self.assertEqual(d['new_calls'],0)
        eight = d['panels']['8b']
        legend = eight['legend']
        self.assertEqual(legend['on_requested_off']['false_accept'],8)
        self.assertEqual(legend['off_requested_on']['false_accept'],0)
        self.assertEqual(sum(v['same_valid_answer_as_gray'] for v in eight['geometry'].values()),32)
        rows = self.rows()
        record = api.score(self.manifest,rows,self.record['packets'],with_directions=True)
        panels = record.pop('directions')
        self.assertEqual(self.grade(rows),record)
        self.assertEqual([panels['native'][k]['false_accept'] for k in ('off_requested_on','on_requested_off')],[8,8])
        for r in rows:
            r['answer'] = 'INVALID'
        record = api.score(self.manifest,rows,self.record['packets'],with_directions=True)
        for item in record['directions']['geometry'].values():
            self.assertEqual(item['invalid'],8)
            self.assertFalse(item['same_valid_answer_as_gray'] or item['false_accept'] or item['false_reject'])
