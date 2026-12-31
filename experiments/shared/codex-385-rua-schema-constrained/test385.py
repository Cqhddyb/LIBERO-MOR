from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parent))
import peer385 as peer
from peer385 import grammar as g


class TestGrammar(unittest.TestCase):
    def test_all_prefixes(self):
        for a,b in [([1,2],[2,3]),([1,2,4],[1,3,4]),([4,5,1,7],[4,5,2])]:
            tree = g.trie([a,b],9)
            found = []
            def walk(p):
                for k in tree[tuple(p)]:
                    if k==9:
                        found.append(p)
                    else:
                        walk([*p,k])
            walk([])
            self.assertCountEqual(found,[a,b])
        for bad in [([1],[1,2]),([1],[1]),([9],[5]),([1]*24,[2])]:
            with self.assertRaises(ValueError):
                g.trie(bad,9)

    def test_admission(self):
        controls = []
        for text,frames,k,val in g.checks()*2:
            controls.append(dict(input_tokens='1'*64,length=30,generated=[1,2],text=g.enc({k:val}).decode(),
                                 prompt=peer.sha(text.encode()),images=list(map(peer.sha,frames))))
        p = peer.protocol()
        doc = dict(protocol='schema-constrained-v1',checks=controls,stack=peer.base.STACK,
                   snapshot=peer.parent.SNAPSHOT,cap=g.CAP,code=[p['worker'][n] for n in peer.NAMES])
        self.assertEqual(peer.qualify(doc),peer.pin(doc))
        controls[0]['text'] = controls[4]['text'] = controls[1]['text']
        self.assertTrue(peer.examine(doc)['items'][0]['parsed'])
        self.assertFalse(peer.examine(doc)['items'][0]['correct'])
        with self.assertRaises(ValueError):
            peer.qualify(doc)
        controls[0]['text'] = '{}'
        self.assertFalse(peer.examine(doc)['repeated'])
        self.assertFalse(peer.examine(doc)['items'][0]['parsed'])

    def test_code_only(self):
        files = peer.package()
        self.assertEqual(set(files),{*peer.NAMES,'snapshot.json'})
        for n in peer.NAMES:
            compile(files[n],n,'exec')
        self.assertNotIn('torch',sys.modules)
        self.assertEqual(len({peer.pin([s,list(map(peer.sha,r))]) for s,r,k,v in g.checks()+peer.wire.smoke()}),6)


if __name__=='__main__':
    unittest.main()
