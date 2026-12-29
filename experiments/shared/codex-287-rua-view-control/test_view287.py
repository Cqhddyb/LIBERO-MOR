from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

import exam287 as e
from test_binding283 import samples


class CameraControl(unittest.TestCase):
    def test_missing(self):
        a,b = e.panels().values()
        self.assertEqual([len(v['requests']) for v,_ in (a,b)],[128,4672])
        for v,_ in (a,b):
            for q in v['requests']:
                side,ticket,original,kept = q['source']
                self.assertEqual(q['images'][kept],original[kept])
                self.assertEqual(q['images'][1-kept],e.api.GRAY)
                self.assertEqual(q['key'],e.api.question(q['text'],q['images']))

    def test_synthetic_views(self):
        refs = samples()
        original = e.base.schedule(refs,'dev')
        new = e.missing(original)
        answers = {}
        for r in refs:
            for m,options in e.api.ALIASES.items():
                for side,rgb in zip(r['order'],r['rgb'],strict=True):
                    for k in e.control.VIEWS:
                        q = e.control.key(e.api.text(r['instruction'],m),rgb,k)
                        tool = e.api.swap.route(r['goal'],side if k in ('both','front') else 1)
                        answers[q] = 'ABCD'[options.index(tool)]
        self.assertEqual(len(answers),len(new['requests'])+len(original['requests']))
        for panel in e.control.analyze(refs,answers).values():
            self.assertEqual(panel['both']['all_eight'],2)
            self.assertEqual(panel['front']['all_eight'],2)
            self.assertEqual(panel['wrist']['by_goal']['split']['both'],0)
            self.assertEqual(panel['neither']['vs_both']['single']['losses'],4)
        answers.popitem()
        self.assertRaises(ValueError,e.control.analyze,refs,answers)

    def test_pins(self):
        files = e.sources()
        self.assertEqual(e.sha(files['infer283.py']),e.worker.profile()['worker'])
        self.assertEqual(e.host.gate(e.read(e.base.HERE/'gate.json')),e.ANCHOR)
        with TemporaryDirectory() as temp:
            for k,b in files.items():
                (Path(temp)/k).write_bytes(b)
            probe = 'import sys;sys.path.insert(0,".");import host283 as h;print(h.pin(h.worker.profile()))'
            self.assertEqual(subprocess.check_output([sys.executable,'-B','-I','-S','-c',probe],cwd=temp)
                             .decode().strip(),e.host.PROFILE)

    def test_integrity(self):
        for v in (-1,True,2):
            self.assertRaises(ValueError,e.control.partial,[e.pin(1),e.pin(2)],v)
        self.assertRaises(ValueError,e.control.partial,[e.pin(1),e.api.GRAY],1)
        flags = e.control.transitions('INVALID','TT','TT')
        self.assertEqual((flags['gains'],flags['changed_valid'],flags['invalid_either']),(1,0,1))

    def test_packet_bytes(self):
        try:
            import numpy as np
        except ImportError:
            self.skipTest('numpy needed only for the materialization test')
        with TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            for k,b in e.sources().items():
                (root/k).write_bytes(b)
            images = [np.full((256,256,3),v,dtype=np.uint8) for v in (17,208)]
            key = e.pin('synthetic')
            (root/key).mkdir()
            np.savez(root/key/'private.npz',agentview_color=images[0],robot0_eye_in_hand_color=images[1])
            actual = [e.sha(v.tobytes()) for v in images]
            text = e.api.text('put the objects in their bins','forward')
            for idx in (0,1):
                pair = e.control.partial(actual,idx)
                q = dict(text=text,source=[0,key,actual,idx],images=pair,key=e.api.question(text,pair))
                code = ('import sys,json;from pathlib import Path;sys.path.insert(0,".");import host283 as h;'
                        'p=h.materialize(json.load(sys.stdin),[Path.cwd()]);print(h.sha(p))')
                output = subprocess.check_output([sys.executable,'-B','-I','-c',code],cwd=root,input=e.dump(q))
                expected = b''.join(v.tobytes() if i==idx else bytes([127])*e.worker.SIZE for i,v in enumerate(images))
                self.assertEqual(output.decode().strip(),e.sha(e.worker.wire(text,expected)))


if __name__=='__main__':
    unittest.main()
