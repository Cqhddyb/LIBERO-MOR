"""No simulator or model. Synthetic sinks expose a second, instrumented actuator boundary."""
from contextlib import contextmanager
from copy import deepcopy
from pathlib import Path
import struct
import sys
import unittest

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[2]/'scripts'))
import vla_diag_rua_matched as m
from vla_diag_rua_matched import pin, sha, H, N, ARMS

TEXT = 'synthetic test only'


class Journal:
    def __init__(self):
        self.items = {}

    def claim(self,key,owner,offset,data):
        if key in self.items:
            raise ValueError('spent')
        self.items[key] = [owner,offset,sha(data)]
        def finish(answer):
            if len(self.items[key])!=3:
                raise ValueError('already closed')
            self.items[key].append(sha(answer))
        return finish


class Sink:
    def __init__(self, name, fault):
        self.name, self.fault = name, fault
        self.tick = 0
        self.tape = b''
        self.initial = self.state()
        self.reads = []

    def state(self):
        return dict(robot0_eef_pos=np.array([.1,.05,.93]), robot0_eef_quat=np.array([0.,0.,0.,1.]),
                    robot0_gripper_qpos=np.array([.02,-.02]), evaluator_only='DO NOT SEND')

    def step(self,cmd):
        self.last_written = cmd.astype('<f4').tobytes()
        self.tape += self.last_written
        self.tick += 1
        if self.fault=='modified':
            self.last_written = self.last_written[:-1]+bytes([self.last_written[-1]^128])
        if self.fault=='unknown':
            raise RuntimeError('ambiguous write')
        return self.state()

    def capture(self, view):
        self.reads.append((self.tick,view))
        im = np.zeros((256,256,3),'u1')
        im[0,0] = [0 if self.fault=='repeat' else self.tick//8,1,2]
        im[-1,0] = [4,5,int(view==m.VIEWS[1])]
        im[1,:32,0] = np.frombuffer(bytes.fromhex(sha(self.tape)),np.uint8)
        if self.fault=='changed' and self.name=='adaptive':
            im[2,4,1] = 99
        return im


class Fixture:
    def __init__(self, fault=None, reports=True, text=TEXT):
        self.text = text
        self.worlds, self.sent = {},[]
        self.log, self.fault = Journal(),fault
        self.reg = m.register(pin('task'),pin('screen'),text,pin('brain'),pin('motor'),reports=reports)
        self.workers = {k:m.Worker(self.reg[k],self.prepare,self.ask,self.decode) for k in m.ROLES}

    @contextmanager
    def open(self, arm, key):
        assert self.reg['trials'][arm]==key and key in self.log.items
        self.worlds[arm] = w = Sink(arm,self.fault)
        yield w

    def prepare(self, packet, mode):
        assert packet.text==self.text and len(packet)==4
        f,r,s = packet.arrays()
        assert not f.flags.writeable and not r.flags.writeable and s.shape==(9,)
        assert f[-1,0,2]==0 and r[-1,0,2]==1
        body = m.encode([mode,int(f[0,0,0]),packet.digest()])
        return pin([mode,sha(body)]),body

    def ask(self, body, cut):
        assert list(self.log.items.values())[-1][-1]==sha(body)
        self.sent.append(body)
        if self.fault=='lost':
            raise RuntimeError('reply lost')
        return body

    def decode(self, raw):
        import json
        mode,i,_ = json.loads(raw)
        if mode=='done':
            return True,None,None
        b = np.zeros((H,7), np.float32)
        b[:,6] = np.arange(H)/8-.375
        b[0,1] = -0.
        if mode=='brain':
            if self.fault!='tie':
                b[3:,0] = .25
            return i%2==0,b,None
        if self.fault=='invalid':
            b[-1,6] = np.nan
        return None,b,1

    def run(self, **kwargs):
        return m.execute(self.reg,pin(self.reg),self.text,self.open,self.workers,self.log,lambda:None,**kwargs)


class Success(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.f = Fixture()
        cls.trace = cls.f.run()
        cls.audit = m.audit(cls.f.reg,cls.trace)

    def test_synchronous_fanout(self):
        f,trace,report = self.f,self.trace,self.audit
        self.assertEqual(len(trace['rounds'][0]['calls']),2)
        self.assertEqual(len(trace['rounds'][1]['calls']),4)
        self.assertEqual(len(trace['rounds'][2]['calls']),6)
        self.assertEqual(len(f.sent),2*(1+2+33*3)+3)
        self.assertEqual(len(f.log.items),5+len(f.sent))
        self.assertTrue(all(len(v)==4 for v in f.log.items.values()))
        self.assertEqual(sum(c['deliveries'] for c in report['costs'].values()),284)
        self.assertIsNone(report['costs']['brain']['model_ns'])
        self.assertEqual(report['costs']['motor']['timed'],102)
        self.assertIsNone(report['score'])
        self.assertIsNone(report['pace'])
        for arm,sink in f.worlds.items():
            self.assertEqual(sink.tick,280)
            self.assertEqual(sink.reads,[(i,v) for i in range(0,N+1,H) for v in m.VIEWS])
            self.assertEqual(sha(sink.tape),trace['commands'][arm])
            self.assertEqual(sink.tape[4:8],struct.pack('<f',-0.))
            s = report['arms'][arm]
            self.assertEqual(s['own_exchange_ns']+s['sibling_exchange_ns'],report['exchange_ns'])
            self.assertIs(s['done'],True)

    def test_grant_and_actual_action_differ(self):
        x = self.audit
        self.assertEqual((x['first_writer_tick'],x['first_action_tick']),(8,11))
        self.assertEqual([x['arms'][arm]['returns'] for arm in ARMS],[0,35,35,18])
        self.assertEqual(x['arms']['fixed']['requested'],17)
        self.assertEqual(x['arms']['fixed']['reclaimed'],0)
        self.assertEqual(x['arms']['adaptive']['changed'],17)
        self.assertEqual(x['arms']['adaptive']['to_brain'],17)
        self.assertEqual(x['arms']['adaptive']['terminal_returns'],1)

    def test_no_claims_or_command_change(self):
        f = Fixture('tie',False)
        report = m.audit(f.reg,f.run())
        self.assertEqual(len(f.sent),70)
        self.assertEqual(report['first_writer_tick'],8)
        self.assertIsNone(report['first_action_tick'])
        self.assertIsNone(report['arms']['brain']['done'])
        self.assertEqual(report['arms']['adaptive']['changed'],0)
        self.assertEqual(report['costs']['done']['calls'],0)

    def test_receipt_corruption(self):
        for field in ('wait','cost','call','branch','camera','done','writer','rows','turn','terminal','grant','model'):
            with self.subTest(field=field):
                t = deepcopy(self.trace)
                r = t['rounds'][1]
                if field=='wait': t['wall_ns'] = 1
                if field=='cost': r['calls'][1]['exchange_ns'] = -1
                if field=='call': r['calls'].pop()
                if field=='branch': r['calls'][0]['beneficiaries'] = ['motor']
                if field=='camera': t['camera']['brain']['captures'] -= 1
                if field=='done': t['rounds'][-1]['calls'][0]['choice'] = 1
                if field=='writer': r['dispatch']['fixed']['writer'] = 'brain'
                if field=='rows': r['dispatch']['adaptive']['applied'][4] = pin('invalid')
                if field=='turn': r['tick'] = 1
                if field=='terminal': t['rounds'][-1]['dispatch'] = r['dispatch']
                if field=='grant': t['grants']['motor'][-1]['physical_can_act'] = True
                if field=='model': r['calls'][0]['model_ns'] = 2*m.LIMIT_NS
                self.assertRaises(ValueError,m.audit,self.f.reg,t)


class Refusal(unittest.TestCase):
    def test_failed_and_unknown_remain_spent(self):
        for failure, n in [('changed',0),('modified',2),('invalid',2),('lost',1),('unknown',2)]:
            with self.subTest(failure=failure):
                f = Fixture(failure)
                self.assertRaises((RuntimeError,ValueError),f.run)
                self.assertEqual(len(f.sent),n)
                self.assertEqual(len(f.log.items[f.reg['group']]),3)
                self.assertRaisesRegex(ValueError,'spent',f.run)
                self.assertEqual(len(f.sent),n)

    def test_repeated_actual_input_blocked(self):
        f = Fixture('repeat')
        old = f.prepare
        once = {}
        def repeat(packet,mode):
            return once.setdefault(mode,old(packet,mode))
        f.workers['motor'] = m.Worker(f.reg['motor'],repeat,f.ask,f.decode)
        self.assertRaisesRegex(ValueError,'repeated query',f.run)
        self.assertEqual(len(f.sent),3)
        self.assertEqual([w.tick for w in f.worlds.values()],[8]*4)

    def test_relabel_or_enable_reports_cannot_unlock(self):
        f = Fixture('lost',False)
        self.assertRaises(RuntimeError,f.run)
        f.reg['reports'] = True
        self.assertRaisesRegex(ValueError,'spent',f.run)
        self.assertEqual(len(f.sent),1)

    def test_single_late_statement_cannot_unlock_or_be_substituted(self):
        f = Fixture('tie')
        def interrupt(body,cut):
            if b'"done"' in body:
                raise TimeoutError('terminal lost')
            return f.ask(body,cut)
        f.workers['brain'] = m.Worker(f.reg['brain'],f.prepare,interrupt,f.decode)
        self.assertRaisesRegex(TimeoutError,'terminal',f.run)
        self.assertEqual([w.tick for w in f.worlds.values()],[280]*4)
        self.assertEqual(len(f.log.items[f.reg['group']]),3)
        self.assertRaisesRegex(ValueError,'spent',f.run)

    def test_relabelled_payload_refused_before_worker(self):
        f = Fixture()
        def prepare(packet,mode):
            return pin([mode,packet.digest()]),b'same bytes'
        f.workers['motor'] = m.Worker(f.reg['motor'],prepare,lambda data,cut:f.ask(data,cut),
                                      lambda data:(None,np.zeros((H,7),np.float32),None))
        self.assertRaisesRegex(ValueError,'repeated model-facing bytes',f.run)
        self.assertEqual(f.sent.count(b'same bytes'),1)

    def test_spent_old_input_cannot_be_reissued(self):
        f = Fixture('tie')
        original = f.prepare
        def prepare(packet,mode):
            key,body = original(packet,mode)
            if mode=='motor':
                f.log.claim(key,pin('older service'),0,body)
            return key,body
        f.workers['motor'] = m.Worker(f.reg['motor'],prepare,f.ask,f.decode)
        self.assertRaisesRegex(ValueError,'spent',f.run)
        self.assertEqual(len(f.sent),1)
        self.assertTrue(all(w.tick==0 for w in f.worlds.values()))

    def test_clock(self):
        for times in ((10,9),(0,m.LIMIT_NS)):
            f = Fixture()
            self.assertRaisesRegex(ValueError,'clock',f.run,clock=iter(times).__next__)
            self.assertFalse(f.sent)

    def test_one_world_under_different_names(self):
        f = Fixture()
        shared = Sink('brain',None)
        @contextmanager
        def same(*args):
            yield shared
        f.open = same
        self.assertRaisesRegex(ValueError,'independent',f.run)
        self.assertFalse(f.sent)


if __name__=='__main__':
    unittest.main()
