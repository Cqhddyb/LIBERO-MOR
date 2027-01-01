"""Synthetic transport and ledger refusal tests. Never run a simulator, policy or GPU job."""
from copy import deepcopy
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import transport459 as t
from transport459 import panel, pin, np
import vla_diag_rua_recorded_motor as old_wire

UUID = 'GPU-aaaaaaaa-1111-2222-3333-444444444444'


def packet(i):
    x = np.zeros((256,256,3), np.uint8)
    y = x.copy()
    x[1,7,0], y[11,15,1] = 5, 10
    return dict(instruction='place test pieces in opposite bins',agentview_image=x,robot0_eye_in_hand_image=y,
                robot0_eef_pos=np.array([i/128.,0.,.20],np.float64),robot0_eef_quat=np.array([0.,0.,0.,1.]),
                robot0_gripper_qpos=np.array([.01,-.01]))


def binary(obj):
    return json.dumps(obj,allow_nan=False).encode()+b'\n'


def handshake(actor):
    interface = dict(name='OpenVLA-OFT-joint-fixed-object',wrist=True,uses_language=True,uses_proprio=True,
                     horizon=8,revision=actor['policy'])
    return binary(dict(interface=interface,file_sha256=actor['adapter']))


class Fake:
    def __init__(self):
        self.sent = []

    def __call__(self,key,blob):
        i = len(self.sent)
        self.sent.append(key)
        if i==0:
            if blob!=t.RESET:
                raise ValueError('unexpected reset')
            return t.ACK
        chunk = np.zeros((8,7),np.float32)
        chunk[:,2] = i/128
        chunk[:,6] = np.arange(8)/8-0.5
        return binary(dict(chunk=chunk.tolist(),ms=1.25))


class Transport(unittest.TestCase):
    def setUp(self):
        # The private test fixture is deliberately NOT a registered trial.
        self.plan = panel.verified(HERE/'plan.json',t.PLAN)
        self.actor = self.plan['actor']
        self.fake = Fake()
        x = packet(0)
        self.actual = dict(bddl='a'*64,seed=0,trace='b'*64,end='c'*64,
                           rgb={k:t.sha(x[k+'_image'].tobytes()) for k in panel.entry.gate.CAMERAS})
        task = dict(request_id='fixture',goal='ap-br',start_id='fixture-start',bddl_sha256='a'*64,
                    seed=0,instruction=x['instruction'])
        self.record = dict(task=task,expected=deepcopy(self.actual))
        self.plan['jobs'] = [dict(slot=0,key=panel.trial_key(task,self.actor),request='fixture',kit=t.KIT)]
        self.plan['records'] = [pin(self.record)]
        self.handshake = handshake(self.actor)
        self.claimed = set()

    def open(self):
        with patch.object(t,'PLAN',pin(self.plan)):
            return t.Transport(self.plan,0,self.record,self.actual,self.handshake,self.claimed,self.fake)

    def run_stream(self):
        stream = self.open()
        stream.reset()
        rows = []
        for i in range(70):
            block, ms = stream.predict(packet(i))
            self.assertEqual(ms,1.25)
            stream.queue.extend(block)
            for _ in range(8):
                rows.append(stream.queue.popleft().copy())
        return stream,np.stack(rows)

    def test_all_frames_and_actions(self):
        session,tape = self.run_stream()
        report = session.finish(tape)
        self.assertEqual((len(self.fake.sent),len(set(report['packets'])),len(session.keys)),(71,70,71))
        self.assertEqual(report['actions'],t.sha(tape.tobytes()))
        self.assertEqual(report['wire_views'], self.actual['rgb'])
        self.assertRaises(ValueError,session.finish,tape)
        self.assertRaises(ValueError,session.predict,packet(70))

    def test_first_packet_checked_after_reset_before_prediction(self):
        for k in (t.EXT,t.WRIST,'instruction','extra'):
            self.fake,self.claimed = Fake(),set()
            client = self.open()
            client.reset()
            x = packet(0)
            if k in (t.EXT,t.WRIST):
                x[k] = x[k][::-1]
            else:
                x[k] = 'unauthorized'
            self.assertRaises(ValueError,client.predict,x)
            self.assertEqual(len(self.fake.sent),1)
            self.assertRaises(ValueError,client.predict,packet(0))

    def test_changed_reset_and_counterfeit_reference(self):
        self.actual['end'] = '0'*64
        self.assertRaises(ValueError,self.open)
        self.record['expected'] = self.actual
        self.assertRaisesRegex(ValueError,'unverified reference',self.open)

    def test_stale_queue_or_repeated_reset(self):
        client = self.open()
        client.queue.append(1)
        self.assertRaises(ValueError,client.reset)
        self.assertEqual(self.fake.sent,[])
        client.queue.clear()
        self.assertRaises(ValueError,client.reset)
        client = self.open()
        client.reset()
        self.assertRaises(ValueError,client.reset)
        self.assertRaises(ValueError,self.open().reset)
        self.assertEqual(len(self.fake.sent),1)

    def test_duplicate_after_float32_rounding(self):
        client = self.open()
        client.reset()
        client.predict(packet(0))
        x = packet(0)
        x['robot0_eef_pos'][2] += 1e-12
        self.assertRaisesRegex(ValueError,'spent',client.predict,x)
        self.assertEqual(len(self.fake.sent),2)

    def test_matching_historical_typed_identity(self):
        actor = self.actor
        obs = packet(0)
        blob = t.encode(obs,t.check_handshake(self.handshake,actor))
        key,_ = old_wire.unpack(blob,obs['instruction'])
        self.assertEqual(t.packet_id(actor,blob,obs['instruction']),pin([actor,key]))
        self.assertEqual(t.screen(blob),self.actual['rgb'])
        # 455 used canonical JSON instead of default spacing, same typed identity.
        blob,typed = old_wire.fixed.packet(0)
        historical = t.packet_id(actor,blob,old_wire.fixed.window.TEST)
        self.assertEqual(historical,pin([actor,typed]))
        self.assertIn(historical,self.plan['blocked_other_keys'])

    def test_wrong_direction(self):
        self.record['task']['instruction'] = 'put the two test pieces in the opposite order'
        self.plan['records'][0] = pin(self.record)
        self.assertRaisesRegex(ValueError,'wrong ticket',self.open)

    def test_missing_actions_and_changed_gripper(self):
        stream = self.open()
        stream.reset()
        self.assertRaises(ValueError,stream.finish,np.zeros((560,7),np.float32))
        self.fake,self.claimed = Fake(),set()
        stream,tape = self.run_stream()
        tape[-1,6] = np.nextafter(tape[-1,6],np.float32(1))
        self.assertRaisesRegex(ValueError,'changed application',stream.finish,tape)

    def test_interrupted_request_is_not_reissued(self):
        def stop(key,blob):
            raise TimeoutError
        client = self.open()
        client.reset()
        client.exchange_once = stop
        self.assertRaises(TimeoutError,client.predict,packet(0))
        self.assertEqual(len(self.claimed),2)
        self.assertRaises(ValueError,client.predict,packet(0))

    def test_invalid_handshake_or_lossy_values(self):
        self.handshake = self.handshake.replace(b'"wrist": true',b'"wrist": false')
        self.assertRaises(ValueError,self.open)
        for bad in (True,0.1,1.5):
            self.assertRaises(ValueError,t.decode,binary(dict(chunk=[[bad]*7]*8,ms=1.)))


class Readiness(unittest.TestCase):
    def test_gate_refuses_each_reason_separately(self):
        self.assertTrue(t.ownership(3,UUID,UUID,1001,[3])['only_worker'])
        for u,mem,procs,reason in ((UUID,1001,[],'includes_worker'),(UUID,1001,[3,4],'only_worker'),
                                   (UUID,1000,[3],'model_memory'),(UUID.replace('a','b'),1001,[3],'same_device')):
            with self.assertRaises(ValueError) as c:
                t.ownership(3,UUID,u,mem,procs)
            doc = json.loads(str(c.exception).split(': ',1)[1])
            self.assertIs(doc[reason],False)
            self.assertNotIn('GPU-',str(c.exception))
        self.assertRaises(ValueError,t.ownership,3,UUID,UUID,None,[3])

    def test_subset_and_refused_intersection(self):
        p = panel.verified(HERE/'plan.json',t.PLAN)
        keys = [j['key'] for j in p['jobs']]
        self.assertEqual(len(keys),410)
        self.assertEqual(len(set(keys)),410)
        self.assertEqual(len(p['pilot_slots']),12)
        self.assertEqual(p['pilot_slots'][:2],[0,1])
        self.assertRaises(ValueError,panel.unique,keys,[keys[-1]])
        self.assertRaises(ValueError,panel.unique,keys+[keys[4]],[])
        self.assertIs(p['authorized'],False)
        self.assertIsNone(p['score'])


if __name__=='__main__':
    unittest.main()
