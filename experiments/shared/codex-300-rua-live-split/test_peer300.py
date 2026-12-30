"""Worker and audit protocol tests; no tensor runtime or checkpoint required."""
from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import peer300 as peer
from peer300 import w,p,api,h


def fake(packet,value):
    key,text,_ = w.unpack(packet)
    return dict(question=key,prompt=w.sha(text.encode()),packet=w.sha(packet),token_digest=w.pin(text),
                local_ns=3,input_tokens=40,logits=[float(value=='false'),float(value=='true')],answer=value)


class Peer(unittest.TestCase):
    def test_exact(self):
        self.assertEqual([w.choose(x) for x in [[0.,0.],[2.,1.],[1.,2.]]],['INVALID','false','true'])
        for x in ([0,1],[True,False],[float('nan'),-1.],[0.,float('inf')],[1.]):
            with self.assertRaises(ValueError):
                w.choose(x)

    def test_gate(self):
        spec = w.profile([5,7])
        rows = [fake(w.probe(i%2),w.VALUES[i%2]) for i in range(4)]
        doc = w.gate(spec,rows)
        self.assertEqual(peer.gate(doc),doc['anchor'])
        rows[0]['local_ns'] += 10
        self.assertEqual(peer.gate(doc),doc['anchor'])
        rows[0]['logits'][0] += .1
        with self.assertRaises(ValueError):
            peer.gate(doc)

    def test_tie_ids(self):
        with self.assertRaises(ValueError):
            w.profile([5,5])

    def test_metadata(self):
        for k in ('scene','goal','owner','tick','grant','state','session','index','label'):
            with self.assertRaises(ValueError):
                w.unpack(w.encode(dict(w.json.loads(w.probe(0)),**{k:1})))
        with self.assertRaises(ValueError):
            w.unpack(api.wire.payload('Choose a robot tool.',bytes(w.SIZE*2))[:-1])

    def test_link_and_reorder(self):
        rows,questions = [],[]
        for field in api.FIELDS:
            text = api.prompt('put the demo in the basket',field)
            a,b = bytes(w.SIZE),bytes([127])*w.SIZE
            packet = api.wire.payload(text,a+b)[:-1]
            row = fake(packet,'false')
            rows.append(row)
            d = dict(packet=row['packet'],question=row['question'],rgb=[h.sha(a),h.sha(b)],value='false',wait_ns=5,
                     reply=h.sha(w.encode(dict(question=row['question'],answer='false'))+b'\n'))
            questions.append((text,d))
        peer.link(questions,rows[::-1])
        for k,value in (('answer','true'),('packet',h.pin('stale')),('local_ns',6),('question',rows[1]['question'])):
            with self.assertRaises(ValueError):
                peer.link(questions,[dict(rows[0],**{k:value}),rows[1]])
        with self.assertRaises(ValueError):
            peer.link(questions,rows[:1])


if __name__=='__main__':
    unittest.main()
