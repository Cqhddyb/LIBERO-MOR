"""Cross-condition effects are changes on the same requests, not a score difference."""
from copy import deepcopy
from itertools import product
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import conditions333 as c
from conditions333 import pin, oc
from test_paired333 import synthetic


def summarize(roster, cases):
    return c.summarize(roster,cases,pin(roster),pin(cases))


def fixture(mode):
    before,case = synthetic()
    changed = deepcopy(case)
    doc = changed['transport']
    reg = doc['registration']
    for key in (('upper','skill') if mode=='motor' else ('start',)):
        reg[key] = pin(['other',key])
    for r in doc['arms']:
        result = changed['verdicts'].pop(r['key'])
        r.update(plan=pin(reg),key=oc.trial_key(reg,r['arm']))
        changed['verdicts'][r['key']] = dict(result,receipt=pin(r))
    changed['seal'] = pin(doc)
    start = pin('actual handover')
    roster = dict(schema=c.VERSION,mode=mode,requests=[dict(before=before,after=pin(reg),handover=start)])
    return roster,[dict(before=dict(handover=start,case=case),after=dict(handover=start,case=changed))]


class ConditionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.examples = [c.held_sensor(i) for i in (1,2)]

    def test_all_256_patterns(self):
        masks = [''.join(t) for t in product('01',repeat=4)]
        res = c.transitions(list(product(masks,repeat=2)))
        for k in res['by_permission'].values():
            self.assertEqual(k['gain'],64)
            self.assertEqual(k['loss'],64)
        for k in res['relative_to_reference'].values():
            self.assertEqual({x for row in k['before_to_after'].values() for x in row.values()},{16})
            self.assertEqual((k['new_gains'],k['lost_gains']),(48,48))
            self.assertEqual(k['retained'],c.rate(16,64))
        with self.assertRaises(ValueError): c.transitions([('0000','0?00')])

    def test_same_margin_different_reasons(self):
        for pattern,label in [('0000','candidate_improved'),('0011','reference_worsened'),('0010','reversal')]:
            result = c.transitions([(pattern,'0001')])
            cd = result['relative_to_reference']['C->D']
            self.assertEqual(cd['new_gain_origin'][label],1)
            self.assertEqual(cd['new_gains'],1)
            self.assertIsNone(cd['retained']['fraction'])
        cd = c.transitions([('0001','0011'),('0001','0000'),('0001','0010'),('0001','0001')])
        changed = cd['relative_to_reference']['C->D']
        self.assertEqual(changed['retained'],c.rate(1,4))
        self.assertEqual(set(changed['lost_gain_origin'].values()),{1})

    def test_held_scalar(self):
        for i,(r,p) in enumerate(self.examples):
            doc = summarize(r,p)
            self.assertEqual((doc['requests'],doc['trials'],doc['score']),(4,32,None))
            self.assertIn('retained wins n/a',c.text(doc))
            for table in doc['endpoints'].values():
                d = table['by_permission']['D']
                self.assertEqual((d['before'],d['after']),(c.rate(3,4),c.rate(3,4)))
                self.assertEqual(d['gain']+d['loss'],0)
                rel = table['relative_to_reference']
                self.assertEqual(rel['B->D']['retained'],c.rate(1,1))
                self.assertEqual(rel['C->D']['new_gain_origin'],
                                 dict(candidate_improved=0,reference_worsened=i,reversal=0))

    def test_integrity_even_when_resealed(self):
        for wrong in ('missing','order','mode','first','condition','duplicate','partial','mixed','self','changed'):
            with self.subTest(wrong=wrong):
                r,p = deepcopy(self.examples[0])
                a = p[0]['after']
                if wrong=='missing': p.pop()
                if wrong=='order': p.reverse()
                if wrong=='mode': r['mode']='motor'
                if wrong=='first': a['handover']=pin('other start')
                if wrong=='condition': p[0]['after']=p[0]['before']
                if wrong=='duplicate': r['requests'].append(r['requests'][0]); p.append(p[0])
                if wrong=='partial': a['case']['verdicts'].popitem()
                if wrong=='mixed': p[0]['after']=self.examples[1][1][0]['after']
                if wrong=='self': a['score']=1
                if wrong=='changed': next(iter(a['case']['verdicts'].values()))['strict']=None
                with self.assertRaises(ValueError): summarize(r,p)
        r,p = self.examples[0]
        with self.assertRaises(ValueError): c.summarize(r,p,pin(r),pin('untrusted'))
        with self.assertRaises(ValueError): c.summarize(r,p,pin('untrusted'),pin(p))

    def test_same_tape_requires_same_outcome(self):
        for mode in ('sensor','motor'):
            r,p = fixture(mode)
            ok = summarize(r,p)
            self.assertEqual(ok['requests'],1)
            self.assertTrue(all(t['first_command'] is None for t in ok['by_request'][0]['changes'].values()))
            for result in p[0]['after']['case']['verdicts'].values():
                result['tolerant']=True
            with self.assertRaisesRegex(ValueError,'same physical commands'): summarize(r,p)

    def test_observation_and_proposal_history(self):
        r,p = fixture('sensor')
        a = p[0]['before']['case']['transport']['arms'][0]
        b = deepcopy(a)
        b['rows'][1]['delegate'] = not a['rows'][1]['delegate']
        with self.assertRaises(ValueError): c.compare('sensor',a,b)
        b['rows'][1]['packet'] = pin('intervention')
        b['rows'][2]['delegate'] = not a['rows'][2]['delegate']
        self.assertEqual(c.compare('sensor',a,b)['first_packet'],10)
        with self.assertRaises(ValueError): c.compare('motor',a,b)
        b['rows'][0]['applied'][9]=pin('command differs')
        self.assertEqual(c.compare('motor',a,b)['first_command'],9)
        b['rows'][0]['packet']=pin('not matched')
        for mode in ('motor','sensor'):
            with self.assertRaises(ValueError): c.compare(mode,a,b)

    def test_external_files(self):
        r,p = fixture('motor')
        with TemporaryDirectory() as dest:
            root = Path(dest)
            (root/'roster').write_bytes(oc.encode(r))
            (root/'panel').write_bytes(oc.encode(p))
            cmd = [sys.executable,'-B','-I',c.__file__,'--roster',str(root/'roster'),'--panel',str(root/'panel'),
                   '--plan',pin(r),'--seal',pin(p)]
            self.assertEqual(json.loads(subprocess.check_output(cmd,timeout=30)),summarize(r,p))
            bad = subprocess.run(cmd[:-1]+[pin('wrong')],capture_output=True,timeout=30)
            self.assertNotEqual(bad.returncode,0)
            self.assertFalse(bad.stdout)
