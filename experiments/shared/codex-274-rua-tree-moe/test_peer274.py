from copy import deepcopy
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import exam274 as e
from exam274 import old,peer,tree,pin,sha


class Tree(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.contract = e.contract()
        cls.spec = peer.profile()
        cls.log = tree.skill.read(old.HERE/'receipts.json')['dev']

    def legacy_fixture(self):
        # The archived 137 protocol fixes the menu in code rather than as a profile field.
        sample = dict(deepcopy(self.log),protocol='old')
        sample['gate']['profile']['menu'] = [list(v) for v in old.model.WORDS]
        return sample

    def test_known_ledger_and_no_model_substitution(self):
        prior = self.legacy_fixture()
        got = e.bind('dev',prior,prior['gate']['profile'],old.walk,'old')
        self.assertEqual(got,old.verify('dev',self.log))
        self.assertEqual(len(got),22)
        with self.assertRaises(ValueError):
            e.bind('dev',prior,self.spec,old.walk,'old')
        with self.assertRaises(ValueError):
            e.bind('transfer',prior,self.spec,old.walk,self.contract)

    def test_missing_extra_or_wrong_reply(self):
        for key in ('unstable','excess','missing','meter','packet','answer','duplicate'):
            data = self.legacy_fixture()
            c,r = data['calls'],data['receipts']
            if key=='unstable':
                data['gate']['checks'][1]['response'] = '1'*64
            if key=='excess':
                c.append(c[-1]); r.append(r[-1])
            if key=='missing':
                c.pop(); r.pop()
            if key=='meter':
                r[0]['wait_ns'] = c[0]['local_ns']-1
            if key=='packet':
                c[1]['packet'] = '0'*64
            if key=='answer':
                r[0]['answer'] = 'PLATE'
            if key=='duplicate':
                c[1] = c[0]; r[1] = r[0]
            with self.subTest(key=key),self.assertRaises(ValueError):
                e.bind('dev',data,data['gate']['profile'],old.walk,'old')

    def test_matching_synthetic_and_decoder(self):
        self.assertEqual(peer.synthetic(),old.model.synthetic())
        self.assertEqual(peer.unpack(peer.synthetic())[:3],old.model.unpack(old.model.synthetic())[:3])
        for i in range(4):
            b = old.bank()
            k,text,rgb = b.question(e.old.room.PLAN[0],['CHEESE','BASKET','RETRACT'][:i])
            packet = tree.payload(text,bytes(2*peer.SIZE))[:-1]
            self.assertEqual(peer.unpack(packet)[:3],old.model.unpack(packet)[:3])
            self.assertEqual(peer.unpack(packet)[0],i)
            self.assertNotEqual(k,peer.unpack(packet)[1])
        for raw in (b'{}',tree.payload('secret',b'')[:-1],peer.synthetic()+b' '):
            with self.assertRaises(ValueError):
                peer.unpack(raw)

    def test_files(self):
        files = peer.snapshot()['files']
        self.assertEqual(sum(n for n,_ in files.values()),62153198906)
        self.assertEqual(len([f for f in files if f.endswith('.safetensors')]),13)
        with TemporaryDirectory() as name:
            root = Path(name)
            sample = {'test':(3,sha(b'foo'))}
            (root/'test').write_bytes(b'foo')
            peer.verify_files(root,sample)
            (root/'test').write_bytes(b'bar')
            with self.assertRaises(ValueError):
                peer.verify_files(root,sample)

    def test_protocol(self):
        self.assertEqual(self.contract,'0ce0910e5ddb010206f2d350b943c30ab2c9fee3f2c23e3458ac687ec9c8d105')
        self.assertEqual(pin(self.spec),'194a79191b794c63830e119b79922ddb11def6dabbc091efd510531e4566b464')
