from copy import deepcopy
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

import card204 as card
from card204 import api, pin


def toy():
    return dict(schema=api.VERSION,pairs=[dict(group=2,split='dev',prefix='a'*64,early='0.300',
       normal=dict(history='b'*64,late='0.900'),blocked=dict(history='c'*64,late='0.200'))])


def worker(mode):
    return [sys.executable,'-I','-S',str(card.HERE/'worker204.py'),mode]


class MemoryIsolation(unittest.TestCase):
    def test_frozen_pairs(self):
        plan = card.locked()
        self.assertEqual(pin(plan),'f27df9c52304be8d5e36bd0b1d98f24889d3302bae5ea0b4451d58222406cb16')
        self.assertEqual(len([x for x in plan['pairs'] if x['split']=='transfer']),16)
        self.assertEqual(card.part(plan,'pilot')['pairs']+card.part(plan,'rest')['pairs'],plan['pairs'])
        self.assertEqual(len({s['history'] for p in plan['pairs'] for s in [p['normal'],p['blocked']]}),40)

    def test_same_final_request_not_same_session(self):
        events = list(api.schedule(toy()))
        self.assertEqual(len(events),16)
        self.assertEqual([e[3] for e in events[3::4]],[dict(op='DECIDE')]*4)
        self.assertEqual([e[3]['opening'] for e in events[2::4]],['0.900',None,'0.200',None])
        odd = toy()
        odd['pairs'][0]['group'] = 3
        self.assertEqual([e[3]['opening'] for e in list(api.schedule(odd))[2::4]],['0.200',None,'0.900',None])
        for _,_,_,event in events:
            self.assertTrue(set(event)<={'op','tick','opening'})

    def test_reject_bad_profiles(self):
        for patch in (dict(early='.5'),dict(early='1.010'),dict(early=0.25),dict(group=True),dict(extra=0)):
            p = toy()
            p['pairs'][0].update(patch)
            self.assertRaises(ValueError,api.register,p)
        p = toy()
        p['pairs'][0]['normal']['history'] = p['pairs'][0]['blocked']['history']
        self.assertRaises(ValueError,api.register,p)

    def test_fault_separation(self):
        p = toy()
        with TemporaryDirectory() as tmp:
            for mode,expected in [('updated',(1,1,1)),('first_only',(0,1,0)),('carry_over',(1,0,0)),
                                  ('decision_cache',(0,0,0))]:
                doc = api.dispatch(p,pin(p),Path(tmp)/mode,worker(mode))
                report = api.report([(p,pin(p),doc)])
                v = report['results']['dev']
                self.assertEqual((v['appropriate_both'],v['refreshed_both'],v['passed_both_checks']),expected)
                self.assertIsNone(report['physical_score'])
                self.assertEqual((report['exchanges'],report['decisions'],report['distinct_final_requests']),(16,4,1))
                self.assertRaises(FileExistsError,api.dispatch,p,pin(p),Path(tmp)/mode,worker(mode))

    def test_changed_order_or_replayed_transcript(self):
        p = toy()
        with TemporaryDirectory() as tmp:
            d = api.dispatch(p,pin(p),Path(tmp)/'test',worker('updated'))
        self.assertRaises(ValueError,api.report,[(p,pin(p),d)]*2)
        for key,val in [('prior','e'*64),('question','f'*64),('answer','ABSTAIN'),('index',True),('wait_ns',0)]:
            changed = deepcopy(d)
            changed['rows'][3][key] = val
            self.assertRaises(ValueError,api.verify,p,pin(p),changed)
        self.assertRaises(ValueError,api.verify,p,pin(p),dict(d,rows=d['rows'][:-1]))
        d['rows'][3],d['rows'][7] = d['rows'][7],d['rows'][3]
        self.assertRaises(ValueError,api.verify,p,pin(p),d)

    def test_published_controls_and_attribution(self):
        c = card.check()
        self.assertEqual(pin(c),'54d00befdff1cf196dd8bcfa30bf043c579f462e03e1487f0e7168cc7f89c641')
        for name,(live,refresh) in {'updated':(1,1),'first_only':(0,1),'decision_cache':(0,0),'carry_over':(1,0)}.items():
            control = c['controls'][name]
            self.assertIsNone(control['physical_score'])
            self.assertEqual((control['exchanges'],control['decisions'],len(control['processes'])),(320,80,2))
            for split,n in [('dev',4),('transfer',16)]:
                r = control['results'][split]
                self.assertEqual((r['pairs'],r['appropriate_both'],r['refreshed_both'],r['passed_both_checks'],
                                  r['ambiguous_inputs'],r['invalid']),(n,n*live,n*refresh,n*live*refresh,0,0))
        plan = card.locked()
        x = card.load(plan,'pilot')
        x['updated'],x['carry_over'] = x['carry_over'],x['updated']
        self.assertRaises(ValueError,card.check_controls,card.part(plan,'pilot'),x)

    def test_invalid_action_is_retained(self):
        p = toy()
        with TemporaryDirectory() as tmp:
            script = "import sys,hashlib,json\nfor s in sys.stdin.buffer:\n print(json.dumps(dict(question=hashlib.sha256(s[:-1]).hexdigest(),answer='DONE' if json.loads(s)['op']=='DECIDE' else 'ACK')),flush=True)"
            doc = api.dispatch(p,pin(p),Path(tmp)/'trial',[sys.executable,'-I','-c',script])
        r = api.report([(p,pin(p),doc)])['results']['dev']
        self.assertEqual((r['invalid'],r['passed_both_checks'],r['same_action_both']),(4,0,0))

    def test_uncertain_response_left_pending(self):
        p = toy()
        with TemporaryDirectory() as tmp:
            out = Path(tmp)/'no-reply'
            self.assertRaises(ValueError,api.dispatch,p,pin(p),out,[sys.executable,'-I','-c','input()'])
            self.assertTrue((out/'pending.json').exists())
            self.assertFalse((out/'transcript.json').exists())
            self.assertRaises(FileExistsError,api.dispatch,p,pin(p),out,worker('updated'))
