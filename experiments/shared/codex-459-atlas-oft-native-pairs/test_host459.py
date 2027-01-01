"""Synthetic host/relay checks. Do not open a robot, registered image or policy."""
from contextlib import ExitStack
from copy import deepcopy
from io import BytesIO
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parent))
import host459 as h
import test459 as f
from test_relay459 import Memory
from transport459 import pin, np, sha


class Replay(unittest.TestCase):
    def setUp(self):
        n = h.N
        tape = np.zeros((n,7),'<f4')
        calls = [[i*10000000+100,i*10000000+700] for i in range(0,n,8)]
        clock = dict(wall_ns=[i*10000000 for i in range(n+1)],sim_s=[i/20 for i in range(n+1)],
                     requests_ns=calls,blocked_ns=calls)
        physics = dict(commands_sha256=sha(tape.tobytes()), process=dict(terminal=dict(strict_first=50)))
        details = dict(states=[pin(i) for i in range(n)],xyz=[],j2_rad=[])
        self.tape = tape
        self.primary = dict(physical=deepcopy(physics),private=dict(details,clock=clock),
                            online=dict(clock=h.clock_report(clock,n,50)))
        self.replay = (tape.copy(),physics,deepcopy(details),None)

    def check(self):
        return h.replay_check(self.primary,self.tape,self.replay)

    def test_both_windows(self):
        self.assertEqual(self.check(), self.primary['physical'])
        times = self.primary['online']['clock']
        self.assertEqual([times[x]['complete_calls'] for x in ('full','first_strict')],[70,7])
        self.assertEqual(times['full']['sim_s'],28.)

    def test_interior_state(self):
        self.replay[2]['states'][330] = pin(3)
        self.assertRaises(ValueError,self.check)

    def test_different_actions(self):
        self.replay[0][100,3] = -0.
        self.assertRaises(ValueError,self.check)

    def test_forged_first_clock(self):
        self.primary['online']['clock']['first_strict']['blocked_s'] = 0.
        self.assertRaises(ValueError,self.check)

    def test_pid(self):
        self.assertRaises(ValueError,h.witness,dict(key='x'),11,11,{})


class Host(unittest.TestCase):
    def exercise(self, stop=None):
        x = f.Transport()
        x.setUp()
        y = deepcopy(x.record)
        y['task'].update(instruction='synthetic alternative',request_id='fixture-B',goal='ar-bp',bddl_sha256='e'*64)
        y['expected']['bddl'] = 'e'*64
        x.plan['jobs'].append(dict(slot=1,request='fixture-B',key=h.panel.trial_key(y['task'],x.actor),kit=h.panel.KIT))
        x.plan['records'].append(pin(y))
        pair = [(j,r,None) for j,r in zip(x.plan['jobs'],[x.record,y])]
        db = Memory()
        inbox = []
        self.log = []
        self.accepted = 0
        self.proofs = []

        def grant(stage,ticket,proof):
            i = ticket['slot']
            self.log.append((stage,i))
            if stage==stop:
                return False
            if stage=='admitted':
                fake = f.Fake()
                self.relay = h.relay.Relay(x.plan,i,pair[i][1],proof,x.handshake,db,lambda:None,
                                           lambda blob:fake(list(db.db)[-1],blob),inbox.append)
            elif stage=='replay':
                self.proofs.append(self.relay.close(proof))
            return True

        def exchange(key,blob):
            self.relay.step(BytesIO(blob))
            self.assertEqual(key,list(db.db)[-1])
            return inbox.pop()

        def admit(kit,r,trial,index,egl):
            return SimpleNamespace(close=lambda:None),r['expected']

        def episode(env,trial,n,client):
            client.reset()
            rows = []
            for i in range(n//h.H):
                obs = dict(f.packet(i),instruction=client.text)
                block,_ = client.predict(obs)
                client.queue.extend(block)
                rows.extend(client.queue.popleft() for j in range(h.H))
            return np.stack(rows), {}, {}, {}

        def accept(row):
            if stop=='accept':
                return False
            self.assertEqual(row,self.proofs[-1]['transport'])
            self.accepted+=1
            return True

        with TemporaryDirectory() as tmp, ExitStack() as stack:
            for obj,name,new in [(h,'roster',lambda k:(x.plan,pair)),(h,'handover',admit),
                    (h.reset,'configure',lambda p:h.camera.cpu.STACK),(h.sim,'episode',episode),
                    (f.t,'PLAN',pin(x.plan)),(h,'separate',lambda *a:pin({})),(h,'sealed',lambda *a:a[5])]:
                stack.enter_context(patch.object(obj,name,new))
            stack.enter_context(patch.dict(os.environ,{'MUJOCO_EGL_DEVICE_ID':'7'}))
            dest = Path(tmp).resolve()/'mock'
            seal = h.serve(None,dest,7,x.handshake,grant,exchange,accept)
            self.assertEqual(seal,pin(h.read(dest/'pair.json')))
            self.assertRaises(ValueError,h.serve,None,dest,7,x.handshake,grant,exchange,accept)
            self.assertEqual(len(db.db),142)

    def test_pair(self):
        self.exercise()
        self.assertEqual(self.accepted,2)
        self.assertEqual(self.log,[(s,i) for i in (0,1) for s in ('physical','admitted','replay')])

    def test_denial_stops_before_second(self):
        for key in ('physical','admitted','replay','accept'):
            with self.subTest(stage=key):
                self.assertRaises(ValueError,self.exercise,key)
                self.assertEqual(self.accepted,0)
                self.assertEqual({i for _,i in self.log},{0})
                self.assertEqual(len(self.proofs),int(key=='accept'))


if __name__=='__main__':
    unittest.main()
