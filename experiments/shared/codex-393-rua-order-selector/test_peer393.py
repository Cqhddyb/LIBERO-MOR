"""Offline contract: synthetic IDs, synthetic pixels, never starts the worker."""
import copy
import io
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import peer393 as peer
from peer393 import pin, sha, enc, grammar, wire


def mock():
    p = peer.protocol()
    checks = [dict(input_tokens=pin([i]),length=256,generated=[1,i+2,11],text=enc({k:v}).decode(),
                   images=list(map(sha,f)),prompt=sha(q.encode())) for i,(q,f,k,v) in enumerate(grammar.checks())]
    return dict(protocol=p['version'],checks=checks+copy.deepcopy(checks),stack=p['stack'],snapshot=p['snapshot'],
                cap=p['cap'],code=[p['worker'][k] for k in peer.NAMES])


class Contract(unittest.TestCase):
    def test_manifest(self):
        self.assertEqual(peer.lock(), 'c3c61561936bc956525491324e47c332d695918fd03307d765fdc637fbab3c14')
        self.assertEqual(tuple(peer.package()),(*peer.NAMES,'snapshot.json'))
        self.assertEqual(peer.qualify(mock()),pin(mock()))

    def test_decode(self):
        for x in ('{"feedback":1}','{"feedback":"false"}','{"feedback":true,"feedback":false}',
                  '{"first":"far"}','False','{"feedback":true} '):
            self.assertIsNone(grammar.decision(x,'feedback'))
        self.assertIs(grammar.decision('{"feedback":false}','feedback'),False)
        self.assertRaises(ValueError,grammar.values,True)

    def test_no_label_forcing(self):
        trie = grammar.trie([[1,3,2],[1,4,2]],5)
        self.assertEqual(trie[(1,)], [3,4])
        self.assertRaises(ValueError,grammar.trie,[[1,2],[1]],5)
        self.assertRaises(ValueError,grammar.trie,[[1,2],[1,2]],5)

    def test_gate(self):
        for key,val in [('text','{"first":"far"}'),('generated',[1,3,11]),('length',True)]:
            r = mock()
            for i in (0,4):
                r['checks'][i][key] = val
            self.assertRaises(ValueError,peer.qualify,r)
        r = mock()
        r['checks'][7]['generated'][0] += 5
        self.assertRaises(ValueError,peer.qualify,r)

    def test_records(self):
        fixture = mock()
        for j,(q,f,k,v) in enumerate(grammar.checks()):
            raw = wire.packet(q,f)
            self.assertEqual(wire.receive(io.BytesIO(raw)),(raw,q,f))
            self.assertRaises(ValueError,wire.receive,io.BytesIO(raw[:-1]))
            resp = dict(fixture['checks'][j],packet=sha(raw),ns=5)
            turn = peer.project(resp,q,f,k,10,fixture)
            self.assertEqual(turn['value'],v)
            for field,bad in [('wait_ns',4),('wait_ns',peer.LIMIT),('output_tokens',pin(0)),('header',pin(1)),
                              ('length',False),('generated',0),('value',int(bool(v)))]:
                self.assertRaises(ValueError,peer.check_turn,dict(turn,**{field:bad}),q,list(map(sha,f)),k,fixture)
            self.assertRaises(ValueError,peer.project,resp,q+'!',f,k,10,fixture)
            self.assertRaises(ValueError,peer.project,dict(resp,generated=[1]),q,f,k,10,fixture)


if __name__ == '__main__':
    unittest.main()
