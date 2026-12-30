import base64
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
from example296 import Fixture,h,smoke


def answer(letter):
    def ask(line):
        msg = json.loads(line)
        if set(msg)!={'text','rgb'}:
            raise ValueError('unexpected policy input')
        raw = base64.b64decode(msg['rgb'],validate=True)
        assert len(raw)==2*h.SIZE
        key = h.sha(bytes.fromhex(h.sha(msg['text'].encode())+h.sha(raw[:h.SIZE])+h.sha(raw[h.SIZE:])))
        return h.wire.encode(dict(question=key,answer=letter))+b'\n'
    return ask


class Handoff(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.sim = Fixture()
        self.grant = self.sim.grant('ap-br',0,h.pin('external'))
        self.path = self.root/self.sim.session

    def call(self,ask=answer('B')):
        return h.handback(self.root,self.grant,self.sim,ask)

    def test_real_pipe(self):
        smoke()

    def test_menu_and_branch_not_oracle(self):
        for b in h.base.GOALS:
            for user in h.base.GOALS:
                for rotation in range(4):
                    for i,letter in enumerate('ABCD'):
                        sim = Fixture(b)
                        grant = sim.grant(user,rotation,h.pin('profile'))
                        target = self.root/h.pin([b,user,rotation,i]);target.mkdir()
                        doc = h.handback(target,grant,sim,answer(letter))
                        j = (rotation+i)%4
                        k = 'pr'[j%2]
                        self.assertEqual(sim.operations[1:],[('wait',None) if j<2 else ('first',b[-1]),('second',k)])
                        self.assertEqual(doc['outcome']['witnessed'],(j<2)==(user==b) and k==user[-1])
                        self.assertEqual(doc['simulated_suffix_us'],28_000_000)
                        self.assertGreaterEqual(doc['total_ns'],sum(x['elapsed_ns'] for x in doc['returns'])+
                                                doc['decision']['wait_ns']+doc['decision']['camera_ns'])

    def test_bad_letter_no_default(self):
        doc = self.call(answer('AB'))
        self.assertEqual((self.sim.tick,doc['outcome'],doc['returns']),(280,None,[]))
        self.assertFalse((self.path/'grant1.json').exists())
        self.assertRaises(FileExistsError,self.call)

    def test_late_image(self):
        self.grant['images'].reverse()
        self.assertRaises(ValueError,self.call)
        self.assertFalse((self.path/'issued.json').exists())

    def test_wrong_observation_owner(self):
        self.sim.owner = 'last-controller'
        self.assertRaises(ValueError,self.call)

    def test_reentrant_advance(self):
        def ask(line):
            self.sim.tick += 1
            return answer('A')(line)
        self.assertRaises(ValueError,self.call,ask)
        self.assertEqual(len(self.sim.operations),1)

    def test_failed_ask_spends_session(self):
        def drop(_):
            raise TimeoutError('discarded')
        self.assertRaises(TimeoutError,self.call,drop)
        self.assertRaises(FileExistsError,self.call)
        self.assertTrue((self.path/'issued.json').exists())
        self.assertFalse((self.path/'grant1.json').exists())

    def test_requested_bytes_not_just_endpoint(self):
        original = self.sim.execute
        def corrupt(token,op,confirm):
            def send(x,y):
                if self.sim.tick==456:
                    try:
                        confirm(x,b'\x01'+y[1:])
                    except ValueError:
                        pass  # A host cannot mask a lost command by resending it.
                confirm(x,y)
            original(token,op,send)
        self.sim.execute = corrupt
        self.assertRaises(ValueError,self.call)
        self.assertFalse((self.path/'return1.json').exists())
        self.assertFalse((self.path/'grant2.json').exists())
        self.assertRaises(FileExistsError,self.call)

    def test_missing_confirmations(self):
        self.sim.execute = lambda *_: None
        self.assertRaises(ValueError,self.call)
        self.assertFalse((self.path/'return1.json').exists())

    def test_late_return(self):
        orig = self.sim.stamp
        self.sim.stamp = lambda: dict(orig(),owner='late') if self.sim.tick==560 else orig()
        self.assertRaises(ValueError,self.call)
        self.assertFalse((self.path/'grant2.json').exists())

    def test_prefix_not_endpoint(self):
        self.grant['prefix'] = h.pin('other')
        self.assertRaises(ValueError,self.call)
        self.assertFalse((self.path/'issued.json').exists())

    def test_budget_includes_preloaded_images(self):
        self.grant['boundary_ns'] -= 500_000
        doc = self.call()
        self.assertGreaterEqual(doc['pre_entry_ns'],500_000)
        self.assertGreaterEqual(doc['decision_ready_ns'],doc['pre_entry_ns']+doc['decision']['camera_ns']+
                                doc['decision']['wait_ns'])
        self.assertGreaterEqual(doc['total_ns'],doc['decision_ready_ns']+sum(x['elapsed_ns'] for x in doc['returns']))

    def test_end_judge_cannot_rewrite_prefix(self):
        old = self.sim.evidence
        def wrong():
            data = old()
            data['streams']['atoms']['ap'] = '1'+data['streams']['atoms']['ap'][1:]
            return data
        self.sim.evidence = wrong
        self.assertRaises(ValueError,self.call)
        self.assertFalse((self.path/'sealed.json').exists())
        self.assertTrue((self.path/'return2.json').exists())
        self.assertRaises(FileExistsError,self.call)

    def test_reject_disjoint_motion_peaks(self):
        old = self.sim.evidence
        def bad():
            evidence = old()
            for tick in (6,7,8):
                evidence['motion'][2][tick-1][0] = .029999
            return evidence
        self.sim.evidence = bad
        self.assertRaisesRegex(ValueError,'claimed motion',self.call)
        self.assertFalse((self.path/'sealed.json').exists())

    def test_no_camera_side_effect(self):
        def capture():
            self.sim.sites['first'] = 'r'
            return self.sim.images
        self.sim.capture = capture
        self.assertRaises(ValueError,self.call)
        self.assertFalse((self.path/'issued.json').exists())

    def test_prompt_and_command_validation(self):
        self.assertRaises(ValueError,h.prompt,'put the bowl\nLeak: A',1)
        self.assertRaises(ValueError,h.decode,'A',True)
        self.assertRaises(ValueError,h.advance,'a'*64,b'\xff'*28)
        self.assertRaises(ValueError,h.advance,'a'*64,b'\x00'*27)


if __name__=='__main__':
    unittest.main()
