"""Artificial records only. Never load a model or reset, step, or replay real physics."""
from copy import deepcopy
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE),str(HERE.parents[2]/'scripts'),str(HERE.parent/'codex-459-atlas-oft-native-pairs')]
import bridge464 as bridge
import score464 as score
import test_matched464 as f
from score464 import lift, ARMS, pin, N, H, require
from vla_diag_rua_matched import sha, observe, VIEWS


def signals(role,pass_task):
    data = []
    j = role//2
    z = 60000 if role%2==0 else 120000
    for t in range(N):
        row = [0]*12+[0,0,7,7,0,75000]
        if pass_task and 12<=t<50:
            row[12],row[13] = 1<<j,3<<(2*j)
            if 18<=t<44:
                row[4*j+2] = z
                row[14] ^= 1<<j
        data.append(row)
    return data


def artificial():
    # Explicitly replace the screen, so these synthetic fixtures cannot pass as a real catalog start.
    start = deepcopy(score.select('438-01'))
    sink = f.Sink('brain',None)
    start['screen']['rgb'] = {k:sha(sink.capture(k).tobytes()) for k in VIEWS}
    screen = lift.view.project(start['screen'])
    plan = score.design(start,pin('brain'),pin('motor'),True)
    ev = dict(plan=pin(plan),sessions=[])
    for role,reg in enumerate(plan['jobs']):
        text = lift.task.generate(start['index'],role)[0]['instruction']
        sim = f.Fixture(text=text)
        sim.reg = reg
        control = sim.run()
        arms = {}
        for a in ARMS:
            key = reg['trials'][a]
            first = lift.view.explain(key,screen,screen,'returned',dict(zip(('front','wrist'),start['screen']['rgb'].values())))
            tape = sim.worlds[a].tape
            intervals = []
            for k in range(0,len(tape),28*H):
                data = tape[k:k+28*H]
                intervals.append(dict(applied=sha(data),axes=sha(b''.join(data[q:q+24] for q in range(0,len(data),28))),
                                      grip=sha(b''.join(data[q+24:q+28] for q in range(0,len(data),28))),
                                      state=pin(['state',k]),contacts=pin(['contacts',k])))
            ok = role in ((0,2) if a=='adaptive' else (1,2))
            primary = dict(first=first,blocks=intervals,commands=sha(tape),states=pin('state'),raw=pin('raw'),
                           sim_us=N*50000,signals=signals(role,ok))
            replay = dict(replayed=pin(score.motion(start,key,primary)),replay_ns=2,
                          attested=score.replay_token(start,key,primary)['attested'])
            arms[a] = dict(primary=primary,replay=replay,separate_process=True)
        ev['sessions'].append(dict(physical=arms,control=control))
    return start,plan,ev


class Recount(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.start,cls.plan,cls.ev = artificial()

    def count(self, ev):
        return score.recount(self.start,self.plan,pin(self.plan),ev,pin(ev))

    def test_matched_reversals(self):
        doc = self.count(self.ev)
        self.assertEqual(doc['physical_trials'],16)
        self.assertIsNone(doc['leaderboard'])
        self.assertEqual(doc['card']['adaptive_vs']['fixed'],dict(failure_opportunities=2, rescued=1,
                         at_risk=2,harmed=1,both_pass=1,neither=1))
        for arm in ARMS:
            facts = doc['card']['arms'][arm]
            self.assertEqual(facts['nominal20'],4)
            self.assertEqual(facts['strict'],2)
            self.assertEqual(facts['done'],dict(tp=2,fp=2,tn=0,fn=0))
        self.assertEqual(doc['card']['changed_action'],4)

    def test_artificial_screen_is_never_real(self):
        self.assertRaises(ValueError,score.recount,score.select('438-01'),self.plan,pin(self.plan),self.ev,pin(self.ev))

    def test_reject_incomplete_relabelled_or_mismatched(self):
        for mode in ('missing','missing_arm','identity','sim','height','raw','command','pid','first','replay','key'):
            with self.subTest(mode=mode):
                data = deepcopy(self.ev)
                s = data['sessions'][2]
                u = s['physical']['adaptive']
                if mode=='missing': data['sessions'].pop()
                if mode=='missing_arm': s['physical'].pop('fixed')
                if mode=='identity': data['sessions'].reverse()
                if mode=='sim': u['primary']['sim_us'] -= 1
                if mode=='height': u['primary']['signals'][11][2] += 1
                if mode=='raw': u['primary']['raw'] = pin('other')
                if mode=='command': u['primary']['blocks'][0]['applied'] = pin('other')
                if mode=='pid': u['separate_process'] = 1
                if mode=='first': u['primary']['first']['admitted'] = False
                if mode=='replay': u['replay']['attested'] = pin('x')
                if mode=='key':
                    s['control']['rounds'][0]['calls'][0]['key'] = data['sessions'][1]['control']['rounds'][0]['calls'][0]['key']
                self.assertRaises(ValueError,self.count,data)

    def test_replay_must_claim_before_launch_and_run_elsewhere(self):
        t = self.ev['sessions'][0]['physical']['motor']
        reg = self.plan['jobs'][0]
        key = reg['trials']['motor']
        with TemporaryDirectory() as temp:
            base = Path(temp).resolve()
            child = base/key
            child.mkdir()
            tape = b'artificial'
            p = dict(t['primary'],commands=sha(tape))
            lift.save(child/'measured.json',p)
            (child/'applied.bin').write_bytes(tape)
            book = f.Journal()
            calls = []
            def submit(*args):
                calls.append(1)
                self.assertIn(pin(['replay',key]),book.items)
                self.assertTrue((child/'replay.spent').is_file())
                return os.getpid(),t['replay']
            for _ in range(2):
                self.assertRaises(ValueError,bridge.independent,self.start,0,reg,'motor',p,base,book,submit,lambda:None)
            self.assertEqual(calls,[1])


class Motor(unittest.TestCase):
    def test_original_lower_key_no_transpose_or_rebin(self):
        import test459 as fixtures
        import transport459 as original
        spec = original.panel.verified(original.panel.HERE/'plan.json',original.PLAN)['actor']
        adapter = bridge.native_oft(spec,fixtures.handshake(spec),None)
        example = fixtures.packet(1)
        packet = observe(example.pop('instruction'),example)
        identity,raw = adapter.prepare(packet,'motor')
        self.assertEqual(identity,original.packet_id(spec,raw,packet.text))
        _,pixels = raw.split(b'\n',1)
        self.assertEqual(pixels,b''.join(example[k][::-1].tobytes() for k in bridge.codec.VIEWS))
        x = f.np.zeros((8,7),'f4')
        x[:,6] = f.np.arange(8)/8-.125
        delegate,out,ns = adapter.decode(json.dumps(dict(chunk=x.tolist(),ms=2.25)).encode()+b'\n')
        self.assertIsNone(delegate)
        self.assertEqual(out.tobytes(),x.tobytes())
        self.assertEqual(ns,2250000)
        self.assertRaises(ValueError,adapter.prepare,packet,'brain')



class Brain(unittest.TestCase):
    def test_challenge_is_not_a_new_fingerprint(self):
        from hashlib import sha256
        f0 = f.Fixture()
        sink = f.Sink('brain',None)
        example = sink.state()
        example.update(agentview_image=sink.capture('agentview'), robot0_eye_in_hand_image=sink.capture('robot0_eye_in_hand'))
        packet = observe(f.TEXT,example)
        def ask(raw,cut):
            done = json.loads(raw[16:])[0]=='done'
            return sha256(raw).digest()+bytes([done,1])+bytes(8)+(b'' if done else bytes(28*8))
        brain = bridge.brain_worker(f0.reg['brain'],ask,prepare_model=f0.prepare)
        key,data = brain.prepare(packet,'brain')
        raw = brain.exchange(data,1)
        delegate,cmd,ns = brain.decode(raw)
        self.assertTrue(delegate)
        self.assertEqual(cmd.shape,(8,7))
        self.assertIsNone(ns)
        self.assertRaises(ValueError,brain.decode,raw)
        self.assertEqual(brain.prepare(packet,'brain'),(key,data))
        fresh = brain.exchange(data,1)
        self.assertNotEqual(fresh,raw)
        self.assertRaises(ValueError,brain.decode,raw)
        other = bridge.brain_worker(f0.reg['brain'],ask,prepare_model=f0.prepare)
        _,report = other.prepare(packet,'done')
        self.assertEqual(other.decode(other.exchange(report,1)),(True,None,None))

    def test_missing_fallback(self):
        brain = bridge.brain_worker(pin('model'),lambda *_:bytes(42),prepare_model=lambda *_:(pin(1),b'input'))
        key,data = brain.prepare(None,'brain')
        self.assertRaises(ValueError,brain.exchange,data,1)
        self.assertRaises(ValueError,brain.prepare,None,'brain')

if __name__=='__main__':
    unittest.main()
