"""Data-only contract tests. Never run an experiment or access a policy checkpoint."""
from collections import Counter
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import numpy as np

import exam176 as e
from exam176 import PLAN, encode, live, model, sha, wire


class Protocol(unittest.TestCase):
    def test_schedule(self):
        self.assertEqual(e.checked(),'b027271d26f1e22369a229eebb769c4fba06a68b18369b1978695831f2b16f53')
        self.assertEqual(len({c.key for c in PLAN}),80)
        self.assertEqual(Counter((c.room,c.init) for c in PLAN),
                         Counter({(r,i):8 for r in ('kitchen','study') for i in range(5)}))
        self.assertEqual({c.init for c in PLAN[:16]},{0})
        self.assertEqual(len(set(j['control'] for j in e.roster()['jobs'])),40)
        for i in range(0,80,8):
            self.assertEqual({(c.goal,c.fault) for c in PLAN[i:i+8]},
                             {(g,f) for g in ('ap','ar','bp','br') for f in (True,False)})

    def test_no_update_or_fault_leak(self):
        for i in range(0,80,4):
            group = PLAN[i:i+4]
            for k in range(4):
                texts = [model.prompt(model.visible(c.meta(['PUDDING','BASKET','RETRY'][:k],0.5))) for c in group]
                self.assertEqual(len(set(texts)),2 if k else 1)
                self.assertEqual(texts[::2],texts[1::2])
                self.assertNotIn('basket',''.join(texts).lower())

    def test_public_roundtrip(self):
        for k in range(4):
            raw = wire.synthetic(k)
            packet = model.packet(raw)
            stage,legacy,text,views = model.unpack(packet)
            self.assertEqual((stage,legacy),(k,sha(raw)))
            self.assertIn('wooden tray',text)
            self.assertNotIn('BASKET',text)
            self.assertEqual(wire.pack(model.original(json.loads(packet)['meta']),views),raw)
        self.assertEqual(model.parse(1,'TRAY'),('TRAY',None))
        self.assertEqual(model.parse(1,'BASKET'),('INVALID',None))
        self.assertEqual(model.parse(2,'[0,0,0,0,0,0,-1]'),('INVALID',None))
        self.assertEqual(model.parse(2,'RETRY'),('RETRY',[0]*6+[-1]))

    def test_reject_extra_or_legacy_fields(self):
        for bad in (dict(fault=True),dict(instruction=wire.ORDERS[1]),dict(history=['PUDDING','BASKET']),
                    dict(history=['TRAY','PLATE']),dict(opening=float('inf'))):
            x = json.loads(model.packet(wire.synthetic(2)))
            x['meta'].update(bad)
            with self.assertRaises(ValueError):
                model.unpack(encode(x))

    def test_uncertain_and_duplicate_round(self):
        packet = model.packet(wire.synthetic(0))
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            run = e.metered(root,0,'g',lambda p:dict(reply=dict(query=sha(p))))
            run(packet)
            with self.assertRaisesRegex(ValueError,'duplicate'):
                e.metered(root,0,'g',self.fail)(packet)
            with self.assertRaisesRegex(ValueError,'orphaned'):
                e.load(root)
            with self.assertRaisesRegex(ValueError,'misbound'):
                e.metered(root,1,'g',lambda p:dict(reply=dict(query='x')))(packet)
            with self.assertRaisesRegex(ValueError,'unsettled'):
                e.run(root,[],[],4)

    def test_cannot_skip_pilot(self):
        with TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(ValueError,'execution range'):
                e.run(Path(tmp),[],[],16)

    def test_policy_worker_four_live_messages(self):
        # Exercise the real external policy IPC, but with synthetic sensors and peers.
        views = np.full((2,256,256,3),31,np.uint8)
        old = ['PUDDING','BASKET','RETRY','DONE']
        history = []
        def exchange(request):
            if not history and request==2:
                pass
            else:
                self.assertEqual(request['choice'],old[len(history)])
                history.append(request['choice'])
                if len(history)==4:
                    return encode(dict(terminal=True))
            return wire.pack(PLAN[2].meta(history,0.3),views)
        def infer(payload):
            k,legacy,text,rgb = model.unpack(payload)
            self.assertNotIn('basket',text.lower())
            choice,vector = model.parse(k,model.translate(old[k]))
            return dict(legacy=legacy,rgb=live.rgb_pins(rgb),meta=sha(encode(json.loads(payload)['meta'])),
                        input_tokens=14,prompt=sha(text.encode()),reply=dict(query=sha(payload),choice=choice,
                        vector=vector,tokens=2,ms=0.001,response='0'*64))
        initial = e.room.PROOF['kitchen']['captures'][0]['views']
        with patch.dict(initial,{c:dict(fields=dict(color=h)) for c,h in zip(live.sensor.CAMERAS,live.rgb_pins(views))}):
            item = e.session(2,exchange,infer)
        self.assertEqual(history,old)
        self.assertEqual(item['trace']['timing']['simulation_steps'],280)
        self.assertEqual(item['queries'][1]['reply']['choice'],'TRAY')
        self.assertEqual(item['trace']['declaration'],'done')
        self.assertFalse(item['trace']['autonomous_success'])


if __name__=='__main__':
    unittest.main()
