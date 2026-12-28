"""Synthetic boundary checks and isolated replay of published triplets."""
from copy import deepcopy
from io import BytesIO
from itertools import product
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
import zipfile

import card242 as c
from card242 import api,inputs,second


def sample():
    return {key:'0'*560 for key in api.ATOMS}


class Tests(unittest.TestCase):
    def test_contacts_and_persistence(self):
        for obj in 'ab':
            k = sample()
            k[obj+'r'] = '0'*551 + '3'*9
            self.assertEqual(api.placement(k,obj),('neither',False))
            k[obj+'r'] = '0'*549+'7'+'3'*10
            k[obj+'p'] = '0'*549+'4'+'0'*10
            api.validate(k)
            self.assertEqual(api.placement(k,obj),('receiver',True))
            k[obj+'p'] = '0'*549+'4'+'3'*10
            self.assertEqual(api.placement(k,obj),('both',True))
            k[obj+'r'] = '3'*559+'7'
            self.assertRaises(ValueError,api.validate,k)
            k[obj+'p'] = '0'*559+'4'
            api.validate(k)
            self.assertEqual(api.placement(k,obj),('neither',True))

    def test_all_destinations_and_contacts(self):
        for before,after,touch in product(api.DEST,api.DEST,api.TOUCH):
            a,b = sample(),sample()
            for trace,goal,hit in [(a,before,'split_only'),(b,after,'shared_only')]:
                for atom,label in [('ap','plate'),('ar','receiver')]:
                    trace[atom] = ('4' if touch in ('both',hit) else '0')+'0'*549+('3' if goal in (label,'both') else '0')*10
            r = api.edit(a,b,'a')
            self.assertEqual((r['split'],r['shared'],r['contact']),(before,after,touch))
            self.assertEqual(r['change']=='follows',before=='plate' and after=='receiver')
            self.assertEqual(r['change']=='unresolved',before in api.DEST[2:] or after in api.DEST[2:])

    def test_marginal_vs_paired(self):
        traces = {k:sample() for k in api.GOALS}
        for k,row in traces.items():
            for atom in k.split('-'):
                row[atom] = '3'*560
        r = api.triplet(traces)
        self.assertEqual({v['unchanged'] for v in r.values()},{'retained'})
        self.assertEqual({v['change'] for v in r.values()},{'follows'})
        m = {'start':r}
        card = api.count(m)
        second.verify_counts(card,m)
        self.assertIsNone(card['unresolved_contact'])
        card['follows_per_start'] = [1,0,0]
        self.assertRaises(ValueError,second.verify_counts,card,m)
        traces['ar-br']['br'] = '0'*560
        self.assertEqual(api.triplet(traces)['a']['unchanged'],'lost')
        self.assertEqual(api.triplet(traces)['b']['change'],'unresolved')

    def test_incomplete_and_invalid(self):
        self.assertRaises(ValueError,api.triplet,{'ar-br':sample()})
        for bad in ('1'*559,'1'*561,'9'*560,'3'*559+'\n',None):
            self.assertRaises(ValueError,api.validate,dict(sample(),ap=bad))
        self.assertRaises(ValueError,api.validate,dict(sample(),later='0'*560))
        self.assertRaises(ValueError,c.jobs,'partial')

    def test_pilot_integrity(self):
        roster = {r['task']['request_id']:r for r,_ in c.cases('pilot')}
        rows = [dict(request=k,actual=deepcopy(v['expected']),atoms=sample()) for k,v in roster.items()]
        self.assertEqual(api.evaluate(roster,rows)['summary']['starts'],2)
        self.assertRaises(ValueError,api.evaluate,roster,rows[:-1])
        self.assertRaises(ValueError,api.evaluate,roster,rows[1:]+[rows[1]])
        rows[0]['actual']['rgb']['agentview']='0'*64
        self.assertRaises(ValueError,api.evaluate,roster,rows)
        rows[0]['actual'] = deepcopy(roster[rows[0]['request']]['expected'])
        broken = deepcopy(roster)
        broken[rows[0]['request']]['task']['goal']=api.GOALS[1]
        self.assertRaises(ValueError,api.evaluate,broken,rows)
        broken = deepcopy(roster)
        broken[rows[0]['request']]['task']['predicates'][0][1]='wrong_object'
        self.assertRaises(ValueError,api.evaluate,broken,rows)
        broken = deepcopy(roster)
        broken[rows[0]['request']]['task']['start_id']='wrong'
        self.assertRaises(ValueError,api.evaluate,broken,rows)

    def inspect(self,part):
        meta,zipdata = c.bundle(part)
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            with zipfile.ZipFile(BytesIO(zipdata)) as z:
                z.extractall(root)
            d = root/'kit'
            roster = inputs.verify(d,meta['index'])
            for model in c.LOW:
                rows,card,events = c.measured(model,part,roster)
                ledger = root/(model+'.json')
                ledger.write_bytes(inputs.encode(rows[::-1]))
                cmd = [sys.executable,'-B','-I','-S',root/'vla_diag_destination_triplets.py',d,
                       '--pin',meta['index'],'--ledger',ledger]
                out = inputs.load(subprocess.check_output(cmd,cwd=root))
                self.assertEqual(events,out['events'])
                self.assertEqual(out['summary'],{k:v for k,v in card.items() if k not in ('events','receipts')})
            self.assertRaises(ValueError,inputs.verify,d,'0'*64)
            (d/'0000'/'episode.bddl').write_bytes(b'not the original')
            self.assertRaises(ValueError,inputs.verify,d,meta['index'])

    def test_export_pilot(self):
        self.inspect('pilot')

    @unittest.skipUnless((c.HERE/'full.json').is_file(),'full audit not yet published')
    def test_full(self):
        self.inspect('full')
        self.assertEqual(c.audit('full'),c.read(c.HERE/'full.json'))
