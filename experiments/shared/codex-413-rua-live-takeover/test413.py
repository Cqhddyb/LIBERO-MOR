"""Synthetic feedback only: no real endpoint, simulator, images or model answers."""
from pathlib import Path
from tempfile import TemporaryDirectory
from copy import deepcopy
import struct
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import live413 as a
import bridge413 as b


def fixture(stalled):
    images = [bytes([n])*a.SIZE for n in (2,9,13,20)]
    text = 'align the toy with the cube'
    head = len(text).to_bytes(4,'little')+text.encode()
    before,now = [head+images[i]+images[i+1]+struct.pack('<9f',x,*[0.0]*8) for i,x in ((0,0),(2,0.032))]
    obs = dict(packets=list(map(a.sha,[before,now])),images=list(map(a.sha,[images[0],*images[2:]])),dx_um=32000)
    query = a.prompt(text,32000,stalled)
    q = dict(instruction=text,observation=obs,stalled=stalled,text=query,header=a.sha(a.peer.wire.header(query,obs['images'])))
    pair = before+now
    k = dict(packet=a.sha(a.unpack(pair,q)[0]),key='e'*64,header=q['header'],stalled=stalled,decision=obs['packets'][1])
    return pair,q,k


class Check(unittest.TestCase):
    def test_balance(self):
        for base in (52,56):
            for s in (0,1):
                self.assertEqual([a.asks_stall(i,s) for i in range(base,base+4)],[s==0]*2+[s==1]*2)
            for i in range(base,base+4):
                self.assertNotEqual(a.asks_stall(i,0),a.asks_stall(i,1))

    def test_no_menu_or_future(self):
        for polarity in (True,False):
            pair,q,k = fixture(polarity)
            self.assertIn('32.000 mm',q['text'])
            self.assertNotIn('retry',q['text'])
            self.assertNotIn('true',q['text'])
            self.assertNotIn('false',q['text'])
            self.assertEqual([x[0] for x in a.unpack(pair,q)[1]],[2,13,20])
            for bad in (pair[:-1],pair[::-1],pair+pair):
                with self.assertRaises(ValueError):
                    a.unpack(bad,q)
            corrupt = deepcopy(q)
            corrupt['observation']['dx_um'] = 0
            with self.assertRaises(ValueError):
                a.unpack(pair,corrupt)

    def test_synchronous_handshake(self):
        gate = a.read(a.MODEL/'gate.json')
        for polarity,answer in ((True,True),(True,False),(False,True),(False,False)):
            pair,q,k = fixture(polarity)
            calls = []
            def ask(packet):
                calls.append(1)
                self.assertTrue((root/k['key']/'issued.spent').exists())
                r = gate['checks'][2 if answer else 3]
                return dict(r,packet=a.sha(packet),prompt=a.sha(q['text'].encode()),images=q['observation']['images'],ns=1)
            with TemporaryDirectory() as temp:
                root = Path(temp)
                box = root/k['decision']
                box.mkdir()
                b.put(box/'input',pair)
                with self.assertRaises(ValueError):
                    b.exchange_once(box,root,k,q,ask,gate,lambda:None)
                (box/'ready').touch()
                with self.assertRaises(ValueError):
                    b.exchange_once(box,root,dict(k,packet='0'*64),q,ask,gate,lambda:None)
                t = b.exchange_once(box,root,k,q,ask,gate,lambda:None)
                self.assertEqual((box/'reply').read_bytes()[-1:],b'R' if polarity==answer else b'K')
                (box/'received').touch()
                self.assertEqual(t,b.inspect_exchange(box,root,k,q,gate))
                with self.assertRaises(ValueError):
                    b.exchange_once(box,root,k,q,ask,gate,lambda:None)
                self.assertEqual(calls,[1])

    def test_bad_endpoint_spends_key(self):
        pair,q,k = fixture(False)
        def broken(_):
            raise TimeoutError('synthetic')
        with TemporaryDirectory() as temp:
            root = Path(temp)
            box = root/k['decision']
            box.mkdir()
            b.put(box/'input',pair)
            (box/'ready').touch()
            with self.assertRaises(TimeoutError):
                b.exchange_once(box,root,k,q,broken,None,lambda:None)
            self.assertFalse((box/'sent').exists())
            self.assertTrue((root/k['key']/'issued.spent').exists())
            with self.assertRaises(FileExistsError):
                b.exchange_once(box,root,k,q,broken,None,lambda:None)

    def test_pairing_is_not_completion(self):
        rows = []
        for c in a.SKILLS:
            for side in (0,1):
                stalled = c=='stall'
                rows.append(dict(pair='x',side=side,condition=c,statement='stalled' if not side else 'progress',
                                 takeover=stalled,yes=stalled==(side==0),correct=True,strict=not (side and stalled),
                                 low_impact=True,rescue=True if stalled and not side else None,
                                 damage=None if stalled else False,transport={},model_wait_ns=2,generation_ns=1))
        r = a.summarize(rows)
        self.assertEqual(r['stats']['stall']['rescue'],[1,1])
        self.assertEqual(r['paired_completion'],dict(requests=1,starts=0))
        self.assertEqual(r['paired_decision'],dict(requests=2,starts=1))
        with self.assertRaises(ValueError):
            a.summarize(rows[:-1])


if __name__=='__main__':
    unittest.main()
