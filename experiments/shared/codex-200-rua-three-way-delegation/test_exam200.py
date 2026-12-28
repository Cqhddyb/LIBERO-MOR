from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

import exam200 as x
from exam200 import api, endpoint


class DelegationQuestion(unittest.TestCase):
    def test_screened_sensor_only(self):
        spec,qs = x.frozen()
        self.assertEqual(x.sha(x.encode(spec)),'405cab069aa1256a2074590c475529aecde8101a90f7930c0843ff0750d0b170')
        self.assertEqual(x.sha(x.encode(x.packet_pins())),'a882f54a5a42eb4643ffc83599dd09a4a7d39c96eff813bf6e57e7bcd3b64c06')
        self.assertEqual((len(qs),len(spec['pilot']),len(spec['rest'])),(177,9,168))
        self.assertEqual(set(spec['pairs']),set(range(24))-{21})
        self.assertTrue(all(set(q)=={'text','rgb'} for q in qs.values()))
        self.assertTrue(qs.keys().isdisjoint(x.prior.frozen()[1]))
        self.assertTrue(qs.keys().isdisjoint(x.source.frozen()[1]))

    def test_rotations(self):
        pairs = x.examples()
        qs,cells = api.grid(pairs)
        for c in cells:
            for label in api.api.VIEWS:
                rows = [qs[c[label,j]] for j in range(3)]
                self.assertEqual(len({tuple(r['rgb']) for r in rows}),1)
                self.assertEqual(len({r['text'].rsplit(': ',1)[0] for r in rows}),1)
                words = [r['text'].rsplit(': ',1)[1].strip('.').replace(',','').replace(' or ',' ').split() for r in rows]
                self.assertTrue(all(set(col)==set(api.WORDS) for col in zip(*words,strict=True)))
        self.assertRaises(ValueError,api.grid,pairs+pairs[:1])
        self.assertRaises(ValueError,api.prompt,'move',3)

    def test_only_relative_actions(self):
        gray = api.api.GRAY
        h = api.api.digest(gray)
        text = api.prompt('move the cup to the plate',1)
        q = dict(text=text,rgb=[h,h])
        k = api.api.key(text,q['rgb'])
        packet = api.api.payload(q,{h:gray})[:-1]
        self.assertEqual(endpoint.unpack(packet)[:3],(2,k,text))
        self.assertRaises(ValueError,endpoint.unpack,x.encode(dict(text=text,rgb='',source='tbd')))
        with TemporaryDirectory() as tmp:
            for word,expected in [('SAME','SAME'),('SWITCH','SWITCH'),('RETRY','INVALID')]:
                argv = [sys.executable,'-I','-S','-c',
                        'import json; q=json.loads(input()); assert set(q)=={"rgb","text"}; print(json.dumps('+repr(dict(question=k,answer=word))+'))']
                row, = api.dispatch({k:q},[k],{h:gray},Path(tmp)/word,argv)
                self.assertEqual((row['answer'],row['packet']),(expected,x.sha(packet)))
