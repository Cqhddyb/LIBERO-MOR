from copy import deepcopy
import io
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

import card205 as c
from card205 import api,encode,pin,worker


def mock(model,order,mode):
    p = c.trial('pilot',order)
    with TemporaryDirectory() as tmp:
        ledger = api.dispatch(p,pin(p),Path(tmp)/'toy',[sys.executable,'-I','-S',str(c.panel.HERE/'worker204.py'),mode])
    def call(meta,word):
        return dict(**meta,encoded=pin(meta['prompt']),decoded=word,output=[1],input_tokens=2,local_ns=1)
    gate = dict(profile=worker.profile(model),checks=[call(dict(prompt=c.sha(worker.CALIBRATION.encode())),'READY')]*4)
    return dict(spec=pin(c.locked()),gate=gate,transcript=ledger,
                calls=[call(meta,r['answer']) for meta,r in zip(c.messages(p),ledger['rows'][3::4],strict=True)])


class Arrival(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.a = mock('2b','ordered','updated')
        cls.b = mock('2b','late','first_only')

    def test_frozen_delivery(self):
        self.assertEqual(pin(c.locked()),'cf7c986113a7e12ced9cf9be8a0afa357b5b734e6131cd0e1380f7a6e4d9efeb')
        for part,n in (('pilot',16),('rest',304)):
            a,b = [[v[3] for v in api.schedule(c.trial(part,k))] for k in c.ORDERS]
            self.assertEqual((len(a),len(b)),(n,n))
            for i,j in ((0,0),(1,2),(2,1),(3,3)):
                self.assertEqual(a[i::4],b[j::4])

    def test_no_reordering_or_cross_episode_history_in_prompt(self):
        for order in c.ORDERS:
            p = c.trial('rest',order)
            stream = io.BytesIO(b''.join(encode(e)+b'\n' for *_,e in api.schedule(p)))
            actual = [(k,chain,t) for k,chain,t in worker.read_events(stream) if t is not None]
            self.assertEqual(len(actual),76)
            self.assertEqual(len({k for k,_,_ in actual}),1)
            self.assertEqual(len({ch for _,ch,_ in actual}),76)
            self.assertEqual([dict(chain=ch,prompt=c.sha(t.encode())) for _,ch,t in actual],list(c.messages(p)))
            for i,(_,_,text) in enumerate(actual):
                self.assertEqual(text.count('Capture tick'),2)
                self.assertEqual(text.index('Capture tick 220')<text.index('Capture tick 240'),order=='ordered')
                self.assertEqual('opening missing' in text,bool(i%2))

    def test_reject_truncated_duplicate_or_privileged_events(self):
        reset,early,late,ask = [e[3] for e in list(api.schedule(c.trial('pilot','ordered')))[:4]]
        for rows in ([ask],[reset],[reset,early,early,ask],[reset,dict(early,outcome=True),late,ask],
                     [reset,dict(early,opening=None),late,ask],[reset,early,reset,late,ask],[reset,early,late,late,ask]):
            self.assertRaises(ValueError,list,worker.read_events(io.BytesIO(b''.join(encode(x)+b'\n' for x in rows))))

    def test_history_bound_transitions(self):
        p,q = [c.trial('pilot',k) for k in c.ORDERS]
        a,b = [(p,pin(p),self.a['transcript'])],[(q,pin(q),self.b['transcript'])]
        r = api.compare(iter(a),iter(b))['paired']['dev']
        self.assertEqual(r['joint'],dict(retained=0,lost=1,gained=0,neither=0))
        self.assertEqual((r['changed_current'],r['changed_missing']),(1,0))
        self.assertRaises(ValueError,api.compare,b,a)
        self.assertRaises(ValueError,api.compare,a,a)
        self.assertRaises(ValueError,api.report,a+b)
        self.assertRaises(ValueError,api.verify,p,pin(p),b[0][2])

    def test_receipt_cross_checks(self):
        c.verify('pilot','2b','ordered',self.a)
        for field,value in [('chain','3'*64),('decoded','DONE'),('local_ns',10**18),('input_tokens',False),
                            ('output',[]),('encoded',None),('prompt','b'*64)]:
            d = deepcopy(self.a)
            d['calls'][0][field] = value
            self.assertRaises(ValueError,c.verify,'pilot','2b','ordered',d)
        for wrong in [('pilot','2b','late'),('pilot','8b','ordered'),('rest','2b','ordered')]:
            self.assertRaises(ValueError,c.verify,*wrong,self.a)
        d = deepcopy(self.a)
        d['calls'][1],d['calls'][3] = d['calls'][3],d['calls'][1]
        self.assertRaises(ValueError,c.verify,'pilot','2b','ordered',d)

    def test_published_joint_results_and_effective_support(self):
        doc = c.check()
        self.assertEqual(pin(doc),'dabd53cb0858c57bee13ae3be776b3867c57864a3ac11f9cf47fd87a1ba4925b')
        self.assertEqual(c.coverage()['transfer'],dict(unique_pairs=3,unique_prompts_by_order=[9,9],
                                                      equal_openings=dict(normal=0,blocked=16)))
        for m,v in doc['models'].items():
            for order in c.ORDERS:
                cost = v['cost'][order]
                self.assertEqual((cost['unique_prompts'],cost['decisions'],cost['setup_generations']),(9,80,8))
                x = v[order]['results']['transfer']
                self.assertEqual((x['refreshed_both'],x['invalid']),(16,0))
            t = v['paired']['transfer']
            self.assertEqual((t['changed_current'],t['changed_missing']),(16,0))
            self.assertEqual(t['joint']['gained' if m=='8b' else 'neither'],16)
        self.assertEqual(doc['new_physical_episodes'],0)

    def test_complete_grid_and_calibration(self):
        d = {'2b':{'ordered':self.a,'late':self.b}}
        self.assertRaises(ValueError,c.audit,{'pilot':d})
        d['8b'] = {k:mock('8b',k,'updated') for k in c.ORDERS}
        r = c.audit({'pilot':d})
        self.assertEqual(r['models']['8b']['paired']['dev']['joint']['retained'],1)
        self.assertIsNone(r['models']['2b']['physical_score'])
        bad = deepcopy(d)
        bad['8b']['late']['gate']['checks'][2] = dict(bad['8b']['late']['gate']['checks'][2],output=[2])
        self.assertRaises(ValueError,c.audit,{'pilot':bad})
        self.assertRaises(ValueError,c.audit,{'rest':d})
