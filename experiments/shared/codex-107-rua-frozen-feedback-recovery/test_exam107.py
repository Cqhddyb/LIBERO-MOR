from copy import deepcopy
import re
import unittest
from unittest.mock import patch

import numpy as np
import exam107 as app
from exam107 import frozen, model, physics, wire, sha


class Frozen(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.practice, cls.exam = frozen.source()

    def test_split_and_pins(self):
        doc, rows = frozen.checked()
        self.assertEqual(doc,physics.DOC)
        self.assertEqual(len(set(j['key'] for j in doc['jobs'])),64)
        self.assertFalse(set(doc['practice']) & {j['parent'] for j in doc['jobs']})
        self.assertEqual(len(rows),32)
        self.assertEqual([j['arm'] for j in doc['jobs'][:4]],['shown','shown','masked','masked'])
        self.assertEqual([c.init for c in physics.PLAN[:4]],[0]*4)
        for arm in frozen.ARMS:
            self.assertEqual([j['index'] for j in doc['jobs'] if j['arm']==arm],list(range(8,40)))

    def test_only_checks_are_masked(self):
        a,b = [frozen.read_note(arm)['text'] for arm in frozen.ARMS]
        self.assertEqual(re.sub(r' (PASS|FAIL)$',' ?',a,flags=re.M),b)
        self.assertEqual(len(a.splitlines()),9)
        self.assertNotIn('fault',a.lower())
        self.assertNotIn('seed',a.lower())
        self.assertNotIn('RETRY',a)

    def test_injection(self):
        with self.assertRaises(ValueError):
            frozen.notes([self.exam[0]]+self.practice[1:])
        note = frozen.read_note('shown')
        with self.assertRaises(ValueError):
            model.unpack(model.packet(wire.synthetic(2),dict(note,text=note['text']+'!')))
        with self.assertRaises(ValueError):
            model.unpack(model.packet(wire.synthetic(1),note))

    def test_simulation_prefix(self):
        row = self.exam[0]
        d = row['online']['decisions'][0]
        packet = wire.synthetic(0)
        old = dict(d['reply'],query=sha(packet))
        a = physics.Decisions(lambda _:old,dict(queries=[sha(packet)]))
        self.assertEqual(a.decide(0,packet,None), dict(reply=old,reused=True,wait_ns=0))
        with self.assertRaises(ValueError):
            a.decide(0,packet,None)
        with self.assertRaises(ValueError):
            physics.Decisions(lambda _:old,physics.JOBS[0]).decide(0,packet,None)

    def test_worker_two_live_calls(self):
        for label in ('DONE','FAILED','INVALID'):
            seen,packets = [],[]
            row = deepcopy(self.exam[0])
            job = deepcopy(physics.JOBS[0])
            words = app.live.words(row)[:2]+['RETRY',label]
            for k in range(4):
                meta = physics.PLAN[0].meta(words[:k],.5)
                packets.append(wire.pack(meta,np.full((2,256,256,3),k,np.uint8)))
                row['online']['decisions'][k]['reply']['query'] = sha(packets[k])
            job['queries'] = [sha(p) for p in packets[:3]]
            def sim(r):
                if type(r) is dict:
                    seen.append(r['choice'])
                return packets[len(seen)] if len(seen)<4 else b'{}'
            def infer(payload):
                stage,query,prompt,_,pin = model.unpack(payload)
                self.assertEqual(stage,len(seen))
                self.assertEqual(pin,job['note'])
                reply = dict(query=query,choice=words[stage],tokens=2,response='b'*64,ms=.01)
                return dict(reply=reply,request=model.request(query,pin),input_tokens=22,note=pin,prompt=sha(prompt.encode()))
            with patch.object(physics,'JOBS',[job]):
                item = app.session(0,row,sim,infer)
            trace = item['trace']
            self.assertEqual(words,seen)
            self.assertEqual(len(item['queries']),2)
            self.assertEqual(trace['timing']['simulation_steps'],40)
            self.assertEqual(trace['declaration'],'done' if label=='DONE' else 'give_up')
            self.assertEqual(trace['events'][-1]['declaration_source'],'adapter' if label=='INVALID' else 'agent')
            self.assertFalse(trace['autonomous_success'])
