"""Anonymous, bounded pipes. The simulator, PID evidence and policy are synthetic fixtures."""
from contextlib import ExitStack
from copy import deepcopy
from io import BytesIO
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from threading import Thread
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parent))
import duplex459 as u
import test459 as f
from test_relay459 import Memory
from duplex459 import host as h, pin, np


def fixture():
    x = f.Transport()
    x.setUp()
    y = deepcopy(x.record)
    y['task'].update(instruction='synthetic alternative',request_id='fixture-B',goal='ar-bp',bddl_sha256='e'*64)
    y['expected']['bddl'] = 'e'*64
    x.plan['jobs'].append(dict(slot=1,request='fixture-B',key=h.panel.trial_key(y['task'],x.actor),kit=h.panel.KIT))
    x.plan['records'].append(pin(y))
    return x,[(j,r,SimpleNamespace(goal=r['task']['goal'])) for j,r in zip(x.plan['jobs'],[x.record,y])]


def timing():
    calls = [[i*10000000+100,i*10000000+7000000] for i in range(0,h.N,h.H)]
    clock = dict(wall_ns=[i*10000000 for i in range(h.N+1)],sim_s=[i/20 for i in range(h.N+1)],
                 requests_ns=calls,blocked_ns=calls)
    return clock,dict(worker_ms=[1.25]*70,clock=h.clock_report(clock,h.N,None))


def motion(env,trial,n,client):
    client.reset()
    commands = []
    for i in range(n//h.H):
        chunk,_ = client.predict(dict(f.packet(i),instruction=client.text))
        commands.extend(chunk)
    clock,online = timing()
    return np.stack(commands),dict(process=dict(terminal=dict(strict_first=None))),dict(clock=clock),online


def child(kit,root,ticket,physics):
    h.save(root/ticket['key']/'replay.json',h.witness(ticket,30,31,physics))
    return pin(physics)


class Duplex(unittest.TestCase):
    def test_full_pair(self):
        x,pair = fixture()
        db,errors,observed = Memory(),[],[]
        def exchange(data):
            if data==f.t.RESET:
                self.fake = f.Fake()
            k = list(db.db)[-1]
            self.assertEqual(db.db[k][2],u.sha(data))
            return self.fake(k,data)
        with TemporaryDirectory() as tmp, ExitStack() as stack:
            def channel():
                left,right = os.pipe()
                return stack.enter_context(os.fdopen(left,'rb')),stack.enter_context(os.fdopen(right,'wb'))
            def admit(kit,r,trial,index,egl):
                return SimpleNamespace(close=lambda:None),r['expected']
            for obj,name,new in [(h,'roster',lambda k:(x.plan,pair)),(h,'handover',admit),
                    (h.reset,'configure',lambda p:h.camera.cpu.STACK),(h.sim,'episode',motion),
                    (f.t,'PLAN',pin(x.plan)),(h,'separate',child),(h.breadth,'checked_trial',lambda *a:{}),
                    (h.components,'validate_events',lambda *a:None),(h.panel.receipts,'check',lambda *a:None)]:
                stack.enter_context(patch.object(obj,name,new))
            stack.enter_context(patch.dict(os.environ,{'MUJOCO_EGL_DEVICE_ID':'7'}))
            c_read,h_write = channel()
            h_read,c_write = channel()
            def stub():
                try:
                    observed.append(u.physical(None,Path(tmp).resolve()/'fixture',7,h_read,h_write,lambda:None))
                except BaseException as error:
                    errors.append(error)
                finally:
                    h_write.close()
            job = Thread(target=stub,daemon=True)
            job.start()
            try:
                result = u.coordinate(None,c_read,c_write,x.handshake,db,lambda:None,exchange)
            finally:
                c_write.close()
                job.join(6)
                if errors:
                    raise errors[0]
            self.assertFalse(job.is_alive())
            self.assertEqual(errors,[])
            self.assertEqual([result['seal']],observed)
            self.assertEqual(len(db.db),146)
            self.assertEqual(c_read.read(1),b'')
            for j,_,_ in pair:
                self.assertEqual(len(db.db[j['key']]),4)
                self.assertEqual(len(db.db[u.replay_key(j['key'])]),4)

    def test_no_crossed_messages(self):
        key = pin('key')
        data = u.line(dict(stage='physical',key=key,payload=None))
        self.assertRaises(ValueError,u.get,BytesIO(data),'admitted',key)
        for bad in (data[:-1],data.replace(b'null',b'null,"payload":null')):
            self.assertRaises(ValueError,u.get,BytesIO(bad),'physical',key)
        self.assertRaises(ValueError,u.get,BytesIO(data),'physical',pin('other'))
        self.assertRaises(ValueError,u.control,BytesIO(u.ack('physical',key,None)),BytesIO(),'admitted',key,None)
        self.assertRaises(ValueError,u.read_line,BytesIO(b'long\n'),4)

    def test_ambiguous_delivery_spent(self):
        x,pair = fixture()
        key = pair[0][0]['key']
        stream = u.line(dict(stage='physical',key=key,payload=None))
        store = Memory()
        with patch.object(h,'roster',lambda k:(x.plan,pair)):
            for _ in range(2):
                self.assertRaises(ValueError,u.coordinate,None,BytesIO(stream),BytesIO(),x.handshake,store,lambda:None,None)
                self.assertEqual(list(store.db),[key])
                self.assertEqual(len(store.db[key]),3)

    def test_corrupt_time_or_process_rejected(self):
        ticket = dict(key=pin('x'))
        physics = dict(process=dict(terminal=dict(strict_first=None)))
        clock,online = timing()
        ms = online.pop('worker_ms')
        online['worker_ms_p50_p95'] = [1.25,1.25]
        result = dict(online=online,physical=physics,replay=pin(physics))
        row = dict(actual={},transport={},result=result)
        payload = dict(receipt=row,clock=clock,worker_ms=ms,process=h.witness(ticket,2,3,physics))
        report = dict(trial=ticket['key'],transport={},exchanges=[{}]+[dict(worker_ms=n) for n in ms])
        with patch.object(h.panel.receipts,'check',lambda *a:None):
            self.assertEqual(u.verify(payload,{},ticket,{},{},report),row)
            for field in ('pid','ms','tick'):
                test = deepcopy(payload)
                if field=='pid':
                    test['process']['replay_pid'] = 2
                elif field=='ms':
                    test['worker_ms'][30] += .01
                else:
                    test['clock']['requests_ns'][17] = [t+10000000 for t in clock['requests_ns'][17]]
                self.assertRaises(ValueError,u.verify,test,{},ticket,{},{},report)


if __name__=='__main__':
    unittest.main()
