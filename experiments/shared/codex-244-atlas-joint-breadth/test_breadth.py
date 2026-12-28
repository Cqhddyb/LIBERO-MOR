"""Counterexamples and an isolated CLI on synthetic traces. No policy or physics calls."""
from copy import deepcopy
from io import BytesIO
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zipfile

sys.path.insert(0,str(Path(__file__).resolve().parent))
import card244 as card
from card244 import scoring as api,gate


def synthetic(record):
    objects = [k+'_1' for k in record['objects']]
    zeros = '0'*api.N
    names = objects[4:]+(['plate_1'] if record['layer']=='shared' else [])
    return dict(request=record['task']['request_id'],actual=deepcopy(record['expected']),
                atoms={k:zeros for k in ('ap','ar','bp','br')},fingers={k:zeros for k in objects},
                impact={k:dict(contacts=zeros,max_mm=0,max_deg=0) for k in names})


def measure(record,data):
    return api.measure(record,data['atoms'],data['fingers'],data['impact'])


class TestJoint(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = card.selected('pilot')
        cls.roster = {r['task']['request_id']:r for r,_ in cls.cases}
        cls.start,cls.common = cls.cases[0][0],cls.cases[-1][0]

    def test_not_a_weak_joint_success(self):
        obj = self.start
        row = synthetic(obj)
        atom = obj['task']['goal'].split('-')[0]
        row['atoms'][atom] = '3'*10+'0'*550
        seen = measure(obj,row)
        self.assertTrue(seen['any_ever'] and seen['lost_all'])
        row['atoms'][atom] = '0'*550+'3'*10
        seen = measure(obj,row)
        self.assertTrue(seen['any_final'])
        self.assertFalse(seen['lost_all'] or seen['strict'] or seen['tolerant'])
        row['atoms'][atom] = '0'*551+'3'*9
        self.assertFalse(measure(obj,row)['any_ever'])

    def test_bystander_contact_is_union_not_sum(self):
        row = synthetic(self.common)
        row['atoms']['ar'] = row['atoms']['br'] = '0'*550+'3'*10
        for name,body in row['impact'].items():
            row['fingers'][name] = body['contacts'] = '0'*558+'11'
            body['max_mm'] = body['max_deg'] = 10
        seen = measure(self.common,row)
        self.assertTrue(seen['tolerant'] and not seen['strict'])
        row['impact']['plate_1']['contacts'] = '0'*557+'111'
        self.assertFalse(measure(self.common,row)['tolerant'])
        for name in row['impact']:
            row['impact'][name]['contacts'] = row['fingers'][name] = '0'*560
        row['impact']['plate_1']['max_mm'] = 10.01
        seen = measure(self.common,row)
        self.assertTrue(seen['strict'] and not seen['tolerant'])
        row['impact'].pop('plate_1')
        self.assertRaises(ValueError,measure,self.common,row)

    def test_targets_remain_released_and_contact_bits_agree(self):
        row = synthetic(self.common)
        row['atoms']['ar'] = row['atoms']['br'] = '0'*550+'3'*10
        row['atoms']['ar'] = row['atoms']['ar'][:-1]+'7'
        self.assertRaises(ValueError,measure,self.common,row)
        row['fingers'][self.common['objects'][0]+'_1'] = '0'*559+'1'
        row['atoms']['ap'] = '0'*559+'4'
        e = measure(self.common,row)
        self.assertFalse(e['strict'] or e['tolerant'])
        self.assertEqual(len(e['placed']),1)
        row['atoms']['bp'] = '0'*559
        self.assertRaises(ValueError,measure,self.common,row)

    def test_identity_is_predicate_not_slot_or_union(self):
        a,b = deepcopy(self.start),deepcopy(self.start)
        b['task']['predicates'].reverse()
        b['task']['arena'] = 'other'
        def event(record,slot):
            present = [j==slot for j in (0,1)]
            return api.event(record,False,False,[10 if x else None for x in present],present)
        x,y,z = event(a,0),event(b,0),event(b,1)
        self.assertEqual(api.breadth([x])['common_placement']['eligible'],0)
        self.assertEqual(api.breadth([x,y])['common_placement']['different_only'],1)
        self.assertEqual(api.breadth([x,z])['common_placement']['same'],1)
        self.assertRaises(ValueError,api.breadth,[x,x])
        self.assertRaises(ValueError,api.event,a,False,False,[560,None],[False,False])

    def test_missing_repeated_or_swapped(self):
        table = [synthetic(r) for r in self.roster.values()]
        self.assertRaises(ValueError,api.score,self.roster,table[:-1])
        self.assertRaises(ValueError,api.score,self.roster,table[:-1]+table[:1])
        table[0]['actual'],table[1]['actual'] = table[1]['actual'],table[0]['actual']
        self.assertRaises(ValueError,api.score,self.roster,table)
        bad = deepcopy(self.start)
        bad['task']['predicates'][0][1] = 'wrong'
        self.assertRaises(ValueError,measure,bad,synthetic(bad))

    def test_pilot_archive(self):
        self.check_archive('pilot')

    @unittest.skipUnless((card.HERE/'full.json').is_file(),'full cohort not released')
    def test_full_archive(self):
        self.check_archive('full')

    def check_archive(self,part):
        doc,raw = card.audit(part)
        self.assertEqual(card.pin(doc),card.pin(card.read(card.HERE/(part+'.json'))))
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            with zipfile.ZipFile(BytesIO(raw)) as z:
                z.extractall(root)
            pin = doc['kit']['index']
            roster = gate.verify(root/'kit',pin)
            entries = [synthetic(r) for r in reversed(list(roster.values()))]
            ledger = root/'synthetic.json'
            ledger.write_bytes(gate.encode(entries))
            command = [sys.executable,'-B','-I','-S',root/Path(api.__file__).name,root/'kit','--pin',pin,'--ledger',ledger]
            got = json.loads(subprocess.check_output(command,cwd=root))
            self.assertEqual(got,api.score(roster,entries))
            self.assertEqual(got['all']['metrics']['strict']['yes'],0)
            (root/'kit/0000/episode.bddl').write_bytes(b'changed')
            self.assertRaises(ValueError,gate.verify,root/'kit',pin)
