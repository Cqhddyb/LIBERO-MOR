from pathlib import Path
import struct
import sys
import tempfile
import unittest

import verify_native as gate
import audit236
sys.path.insert(0,str(audit236.HERE.parents[2]/'scripts'))
import vla_diag_atlas_native_kit as kit


class Admission(unittest.TestCase):
    def setUp(self):
        self.states = [struct.pack('<dd',n+0.5,n) for n in range(30)]
        self.cameras = {name:bytes([n])*196608 for n,name in enumerate(gate.CAMERAS)}
        self.observed = gate.capture(b'toy',42,iter(self.states),self.cameras)
        self.trial = dict(expected=self.observed,task=dict(request_id='test',instruction='lift'))

    def test_full_stream_not_only_final_state(self):
        self.assertEqual(gate.admit(self.trial,self.observed),'lift')
        other = gate.capture(b'toy',42,[self.states[1]]+self.states[1:],self.cameras)
        self.assertEqual(other['end'],self.observed['end'])
        with self.assertRaises(ValueError):
            gate.admit(self.trial,other)
        for states in (self.states[:-1],self.states*2,self.states[:-1]+[b'bad']):
            with self.assertRaises(ValueError):
                gate.capture(b'toy',42,states,self.cameras)

    def test_changed_eye_or_bddl(self):
        swapped = dict(zip(gate.CAMERAS,reversed(self.cameras.values())))
        for wrong in [dict(rgb=swapped),dict(seed=True),dict(bddl='0'*64),dict(end='0'*64),dict(extra='unused')]:
            with self.assertRaises(ValueError):
                gate.admit(self.trial,dict(self.observed,**wrong))
        with self.assertRaises(ValueError):
            gate.capture(b'toy',42,self.states,{'agentview':b''})
        with self.assertRaises(ValueError):
            gate.admit(self.trial,gate.capture(b'toy',42,self.states,swapped))

    def test_ledger(self):
        roster = dict(a=self.trial,b=self.trial)
        a,b = [dict(request=k,actual=self.observed) for k in 'ab']
        self.assertEqual(gate.check_ledger(roster,[b,a]),2)
        for bad in ([a],[a,a],[a,dict(b,request='c')],[a,b,a]):
            with self.assertRaises(ValueError):
                gate.check_ledger(roster,bad)
        with self.assertRaises(ValueError):
            gate.load(b'{"seed":1,"seed":1}')


class Published(unittest.TestCase):
    def test_pilot(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)/'kit'
            doc = kit.export(root,'pilot')
            pin = doc['index_sha256']
            counts = audit236.audit('pilot',root)
            self.assertEqual(counts['verified'],{'molmo':12,'tbd':12})
            entries = list(gate.verify(root,pin).values())
            self.assertEqual(len(entries),12)
            old = kit.CAT.catalog()[1][0][0]['evidence']
            x = entries[0]
            with self.assertRaises(ValueError):
                gate.admit(x,dict(x['expected'],trace=old['trace'],end=old['end']))
            with self.assertRaises(ValueError):
                gate.admit(x,entries[1]['expected'])
            with self.assertRaises(FileExistsError):
                kit.export(root,'pilot')
            with self.assertRaises(ValueError):
                gate.verify(root,'0'*64)
            scene = root/'0000/episode.bddl'
            raw = scene.read_bytes()
            scene.write_bytes(raw+b' ')
            with self.assertRaises(ValueError):
                gate.verify(root,pin)
            scene.write_bytes(raw)
            (root/'extra').touch()
            with self.assertRaises(ValueError):
                gate.verify(root,pin)

    def test_full_if_published(self):
        if not (kit.HERE/'full.json').exists():
            self.skipTest('full export not published')
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)/'kit'
            doc = kit.export(root,'full')
            self.assertEqual(doc['sources'],{'234':330,'189':80})
            self.assertEqual(audit236.audit('full',root)['verified'],{'molmo':410,'tbd':410})
