from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

import exam198 as x
from exam198 import api, endpoint


class ActionQuestion(unittest.TestCase):
    def test_registration_and_no_reissue(self):
        doc,qs = x.frozen()
        self.assertEqual(x.sha(x.encode(doc)),'6108b9d22e4461f7e93aec42f82e2b4813bd9031ad35f5548e32473bac6c5fbc')
        self.assertEqual(set(doc['pilot']+doc['rest']),qs.keys())
        self.assertEqual((len(qs),len(doc['pilot'])),(122,6))
        self.assertEqual(len(x.packet_pins()),122)
        self.assertTrue(set(x.packet_pins().values()).isdisjoint(x.source.packet_pins().values()))

    def test_only_menu_order_changes(self):
        pairs,_ = x.source.examples()
        qs,cells = api.grid(pairs)
        for c in cells:
            for label in api.api.VIEWS:
                a,b = (qs[c[label,j]] for j in (0,1))
                self.assertEqual(a['rgb'],b['rgb'])
                self.assertEqual(a['text'].removesuffix('HOLD or RETRY.'),b['text'].removesuffix('RETRY or HOLD.'))
                self.assertNotIn('ACCEPT',a['text'])
        self.assertRaises(ValueError,api.grid,pairs+pairs[:1])

    def test_wire_and_reply(self):
        gray = api.api.GRAY
        h = api.api.digest(gray)
        text = api.prompt('move the cup to the plate',0)
        q = dict(text=text,rgb=[h,h])
        k = api.api.key(text,q['rgb'])
        packet = api.api.payload(q,{h:gray})[:-1]
        self.assertEqual(endpoint.unpack(packet)[:3],(2,k,text))
        self.assertRaises(ValueError,endpoint.unpack,x.encode(dict(text=text,rgb='',label='positive')))
        with TemporaryDirectory() as tmp:
            for word,expected in [('RETRY','RETRY'),('ACCEPT','INVALID')]:
                argv = [sys.executable,'-I','-S','-c',
                        'import sys,json; q=json.loads(input()); assert set(q)=={"rgb","text"}; print(json.dumps('+repr(dict(question=k,answer=word))+'))']
                row, = api.dispatch({k:q},[k],{h:gray},Path(tmp)/word,argv)
                self.assertEqual(row['answer'],expected)
                self.assertEqual(row['packet'],x.sha(packet))
