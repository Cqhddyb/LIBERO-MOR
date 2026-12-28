"""No simulator, stored actions or learned policies required."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from time import monotonic_ns
import unittest
from unittest.mock import patch

import numpy as np

import live229 as run
from plan229 import fleet, forecast, locked, packet, prompt, sha
from vla_diag_rua_hybrid import INPUTS


def fake():
    plan = locked('pilot')
    samples, prev = [], {}
    at = 0
    for wave in plan['waves']:
        w = dict(index=wave['index'])
        for mode in (('serial','fleet') if not wave['index'] else ('fleet','serial')):
            w[mode] = []
            for k,s in enumerate(wave['slots']):
                ep = fleet.run_key(s['key'],mode)
                slot = k if mode == 'fleet' else 0
                guard = dict(cross=bool(mode=='fleet'),prior=prev.get(slot),spent=True)
                prev[slot] = ep
                ns = dict(start=at,waiting=at+10,submitted=at+20+k,sent=at+33-k,resumed=at+40,finish=at+50)
                w[mode].append(dict(slot=slot,episode=ep,ns=ns,camera_ns=5,guard=guard,
                                    sensors=dict(requests=16,captures=8,hits=8),trace=deepcopy(forecast(s['branch']))))
                if mode == 'serial':
                    at += 60
            at += 60
        samples.append(w)
    return plan,dict(plan=fleet.pin(plan),waves=samples)


class Check(unittest.TestCase):
    def test_schedule(self):
        dev,transfer = locked('pilot'),locked('transfer')
        self.assertEqual([s['branch'] for p in (dev,transfer) for w in p['waves'] for s in w['slots']],
                         list(range(0,80,2)))
        self.assertEqual(len({s['key'] for p in (dev,transfer) for w in p['waves'] for s in w['slots']}),40)

    def test_legal(self):
        doc = fleet.score(*fake())
        self.assertEqual(doc['paired'],8)
        a,b = doc['modes'].values()
        self.assertEqual((a['cross'],b['cross'],a['prior']+b['prior'],b['spent']),(0,8,12,8))
        self.assertEqual(a['direct_ticks'],b['direct_ticks'])
        self.assertEqual([w['all_pending_ns'] for w in doc['windows']],[7,7])

    def tamper(self, fn):
        plan, data = fake()
        fn(data['waves'][0])
        with self.assertRaises(ValueError):
            fleet.score(plan,data)

    def test_reject_changed_identical_arms(self):
        for k in ('packet','requested','commands','states'):
            self.tamper(lambda w:[w[m][0]['trace'].update({k:'a'*64}) for m in ('fleet','serial')])
        self.tamper(lambda w:w['fleet'][1]['trace']['views'][2]['rgb'].reverse())
        self.tamper(lambda w:w['fleet'][0]['trace']['returned'].pop())
        self.tamper(lambda w:w['serial'][2]['sensors'].update(captures=16))

    def test_slot_and_past(self):
        self.tamper(lambda w:w['fleet'].reverse())
        self.tamper(lambda w:w['fleet'][0]['guard'].update(prior=None))
        self.tamper(lambda w:w['fleet'][1]['guard'].update(cross=1))
        self.tamper(lambda w:w['fleet'][2]['guard'].update(spent=False))
        self.tamper(lambda w:w['serial'].pop())

    def test_concurrency(self):
        self.tamper(lambda w:w['fleet'][3]['ns'].update(sent=w['fleet'][0]['ns']['sent']))
        self.tamper(lambda w:w['serial'][1]['ns'].update(start=2))
        self.tamper(lambda w:w['fleet'][2]['ns'].update(finish=999999999999))
        self.tamper(lambda w:w['fleet'][3]['ns'].update(submitted=w['fleet'][3]['ns']['sent']))

    def test_opening_worker(self):
        rgb = [bytes(256*256*3), b'a'*(256*256*3)]
        for gap,answer in ((.749,'RETRY'),(.75,'RETRACT'),(.7499,'RETRACT')):
            text = prompt(gap)
            self.assertEqual(run.run_fixture(text,b''.join(rgb)),dict(question=packet(text,list(map(sha,rgb))),answer=answer))

    def test_isolated_cli(self):
        plan,ledger = fake()
        with tempfile.TemporaryDirectory() as tmp:
            for name,obj in [('plan',plan),('ledger',ledger)]:
                Path(tmp,name).write_text(json.dumps(obj))
            out = subprocess.check_output([sys.executable,'-B','-I','-S',str(Path(fleet.__file__).resolve()),
                                           'plan','ledger'],cwd=tmp)
            self.assertEqual(json.loads(out),fleet.score(plan,ledger))

    def test_end_to_end_fake_motion(self):
        obs = dict(zip(INPUTS[2:], (np.zeros(3), np.array([0.,0.,0.,1.]),np.zeros(2)), strict=True))
        class Env:
            def _get_observations(self): return obs
            def step(self,u): return obs,None,None,None
        env = Env()
        env.env = env
        image = np.zeros((256,256,3),dtype=np.uint8)
        rgb = [sha(image.tobytes())]*2
        tape = np.zeros((280,7),np.float32)
        states = ['x']*280
        prefix = lambda n:[run.base.command_hash(tape[:n]),sha(run.encode(states[:n]))]
        job = dict(index=0,fault=False,prefixes={str(n):prefix(n) for n in (140,220,240)})
        q = packet(prompt(0.),rgb)
        trace = dict(views=[dict(rgb=rgb,opening=0.)]*4, packet=q, decision='RETRY',writers='S'*12+'DS',
                     returned=list(range(20,241,20))+[280],**run.r.prefix(tape,tape,states,280))
        class Link:
            def send(self,x): self.ep = x[2]
            def poll(self,n): return True
            def recv(self): return self.ep,q,'RETRY'
        with (patch.object(run,'forecast',return_value=trace),patch.object(run.r,'state',return_value='x'),
              patch.object(run.base.pc,'check_sim_healthy',return_value=None),
              patch.object(run.base.sensor,'observe',return_value={'color':image})):
            row = run.motion(env,None,job,(tape,tape),0,'example',Link(),monotonic_ns())
        self.assertEqual(row['trace'],trace)
        self.assertEqual(row['sensors'],dict(requests=16,captures=8,hits=8))
        self.assertFalse(image.any())
