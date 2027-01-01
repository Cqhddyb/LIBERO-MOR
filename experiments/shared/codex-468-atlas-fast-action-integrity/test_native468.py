"""In-memory FAST transport only. No real observations, model, physical or persistent keys."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parent))
import native468 as n
from native468 import gate,wire,p,pin,sha
from test459 import packet,binary
from test_gate468 import Decoder


class Loop:
    def __init__(self):
        self.calls = []
        self.audit = p.integrity.ObservedDecoder(Decoder())
        self.lines = []
        self.interrupt = False

    def __call__(self,keys,blob):
        self.calls.append(keys)
        if blob==wire.RESET:
            self.lines.append(gate.encode(dict(reset=0,seed=p.SEED)))
            return wire.ACK
        if self.interrupt:
            raise TimeoutError('no reply')
        i = len(self.calls)-2
        obs = packet(i)
        for name in p.PROP:
            obs[name] = obs[name].astype(np.float32)
        frame = p.fingerprint(p.observation(obs))
        ref = dict(episode=0,index=i,input=frame)
        self.lines.append(gate.encode(dict(attempt=ref)))
        normalized = self.audit.extract_actions('absent' if i==7 else 'Action: 0.125',10,7)
        raw = normalized.copy()
        raw[:,3] = i/128
        raw[:2,0] = -1.25
        raw[:,6] = .125
        raw[-1,1] = -0.
        sent,event = self.audit.finish(raw)
        self.lines.append(gate.encode(dict(receipt=ref,event=event)))
        return binary(dict(chunk=sent.tolist(),ms=1.0))


class Native(unittest.TestCase):
    def setUp(self):
        self.loop = Loop()
        self.claims = set()
        first = packet(0)
        self.actual = dict(bddl='a'*64,seed=0,trace='b'*64,end='c'*64,
                           rgb={k:sha(first[k+'_image'].tobytes()) for k in n.roster.entry.gate.CAMERAS})
        task = dict(request_id='fixture',goal='ap-br',start_id='fixture-start',bddl_sha256='a'*64,
                    seed=0,instruction=first['instruction'])
        self.record = dict(task=task,expected=deepcopy(self.actual))
        self.handshake = binary(dict(interface=p.INTERFACE,file_sha256=n.roster.ADAPTER))

    def start(self):
        # Change the reference fixture only. The offline entry seal and adapter are real.
        original = n.roster.verified
        def fixture(path,seal):
            if seal==n.roster.OFT:
                return dict(records=[pin(self.record)])
            return original(path,seal)
        with patch.object(n.roster,'verified',fixture):
            client = n.Native(0,self.record,self.actual,self.handshake,0,self.claims,self.loop)
        client.reset()
        return client

    def episode(self):
        c = self.start()
        tape = []
        for i in range(56):
            chunk,ms = c.predict(packet(i))
            self.assertEqual(ms,1.)
            c.queue.extend(chunk)
            while c.queue:
                tape.append(c.queue.popleft())
        raw = b''.join(self.loop.lines)
        return c,np.stack(tape),raw

    def test_end_to_end(self):
        c,a,raw = self.episode()
        card = c.finish(a,raw,sha(raw))
        self.assertEqual(card['actions'],sha(a.tobytes()))
        self.assertEqual(len(self.claims),113)
        self.assertEqual([len(keys) for keys in self.loop.calls],[1]+[2]*56)
        self.assertEqual(card['audit']['branches'],{'decoded':55,'missing_header':1})
        self.assertEqual(card['audit']['nonzero_grip_on_fallback'],10)
        self.assertEqual(card['audit']['fallback_ticks'],10)
        self.assertEqual(card['audit']['clipped_ticks'],112)
        self.assertEqual(card['audit']['clipped_by_channel'],[112,0,0,0,0,0,0])
        with self.assertRaises(ValueError):
            c.finish(a,raw,sha(raw))

    def test_same_transformed_input(self):
        c = self.start()
        a,b = packet(0),packet(0)
        b['robot0_eef_quat'][0] = 1e-6  # exact w=1; the adapter maps both to zero axis-angle
        parse = lambda o:n.inputs(wire.encode(o,c.spec),o['instruction'])[0]
        x,y = parse(a),parse(b)
        self.assertNotEqual(x[0],y[0])
        self.assertEqual(x[1],y[1])
        c.predict(a)
        with self.assertRaises(ValueError):
            c.predict(b)
        self.assertEqual(len(self.loop.calls),2)

    def test_repeated_reset(self):
        c = self.start()
        with self.assertRaises(ValueError):
            c.reset()
        with self.assertRaises(ValueError):
            self.start()

    def test_privileged_field(self):
        c = self.start()
        with self.assertRaises(ValueError):
            c.predict(dict(packet(0),role='direct'))
        self.assertEqual(c.state,'stopped')

    def test_admission(self):
        self.actual['trace'] = 'd'*64
        with self.assertRaises(ValueError):
            self.start()
        self.assertFalse(self.loop.calls)
        self.actual = self.record['expected']
        c = self.start()
        x = packet(0)
        x[p.WRIST][0,0,0] = 99
        with self.assertRaises(ValueError):
            c.predict(x)
        self.assertEqual(len(self.loop.calls),1)

    def test_timeout(self):
        c = self.start()
        self.loop.interrupt = True
        with self.assertRaises(TimeoutError):
            c.predict(packet(0))
        with self.assertRaises(ValueError):
            c.predict(packet(0))
        self.assertEqual(len(self.claims),3)
        self.assertEqual(len(self.loop.calls),2)

    def test_short_late_or_wrong_horizon(self):
        for body in (b'{}',b'{',binary(dict(chunk=[[0]*7]*10,ms=120000)),
                     binary(dict(chunk=[[0]*7]*8,ms=1)),binary(dict(chunk=[[.1]*7]*10,ms=1))):
            with self.assertRaises(ValueError):
                n.decode(body)
        c = self.start()
        with self.assertRaises(ValueError):
            c.finish(np.zeros((560,7),np.float32),b'',sha(b''))

    def test_actuator_drift_even_on_signed_zero(self):
        c,a,raw = self.episode()
        self.assertTrue(np.signbit(a[-1,1]))
        a[-1,1] = 0.
        with self.assertRaises(ValueError):
            c.finish(a,raw,sha(raw))

    def test_fallback_cannot_be_substituted(self):
        c,a,raw = self.episode()
        a[70:80] = 0.
        with self.assertRaises(ValueError):
            c.finish(a,raw,sha(raw))

    def test_journal_pin(self):
        c,a,raw = self.episode()
        with self.assertRaises(ValueError):
            c.finish(a,raw,'0'*64)

    def test_wrong_counter_or_order(self):
        c,a,raw = self.episode()
        lines = self.loop.lines
        wrong = n.panel.load(lines[16])
        wrong['event']['nonzero_grip_ticks'] = 0
        for r in [raw[:-1],b''.join(lines[:-1]),raw+lines[-1],
                  b''.join(lines[:1]+lines[3:5]+lines[1:3]+lines[5:]),
                  b''.join(lines[:16]+[gate.encode(wrong)]+lines[17:])]:
            with self.assertRaises(ValueError):
                n.check_log(r,0,c.observations,c.blocks)


if __name__=='__main__':
    unittest.main()
