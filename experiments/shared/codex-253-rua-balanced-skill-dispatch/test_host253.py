"""Synthetic and identity-only host checks, without loading either checkpoint."""
from copy import deepcopy
from pathlib import Path
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import host253 as h
import exam251 as e


class Protocol(unittest.TestCase):
    def setUp(self):
        probe = self.fake(h.pin(dict(text=h.worker.SYNTHETIC)))
        self.gate = dict(ids=[32,33],profile=h.worker.profile(),checks=[probe,dict(probe,local_ns=2)])
        self.pin = h.gate(self.gate)
        self.q = h.pin('unrelated')
        self.doc = dict(gate=self.gate,calls=[dict(wait_ns=5,worker=self.fake(self.q))],order=h.pin([self.q]))

    @staticmethod
    def fake(q):
        return dict(question=q,local_ns=1,token_digest=h.pin([q]),input_tokens=21,
                    **h.worker.result(1.,1.))

    def test_schedule(self):
        schedule,texts = e.frozen()
        self.assertEqual(h.pin(schedule),'88be347994a38926099430a8f16d3c8eb7a5d9c3ab0ba5883e5ccca95b5ebdaf')
        self.assertEqual(len(texts),1366)
        with tempfile.TemporaryDirectory() as d:
            for name in ('pilot','rest'):
                f = Path(d)/name
                f.write_bytes(b''.join(e.api.packet(texts[q])+b'\n' for q in schedule[name]))
                self.assertEqual(h.packets(f,h.pin(schedule[name]),self.pin)[1],schedule[name])

    def test_synthetic_only(self):
        self.assertEqual(h.packets(None,h.pin([]),None),([],[]))
        with self.assertRaises(ValueError):
            h.packets(None,h.pin([self.q]),None)
        with tempfile.TemporaryDirectory() as d:
            f = Path(d)/'packet'
            f.write_bytes(h.encode(dict(text=h.worker.SYNTHETIC))+b'\n')
            with self.assertRaises(ValueError):
                h.packets(f,h.pin([h.sha(f.read_bytes()[:-1])]),self.pin)

    def test_gate(self):
        for field,value in [('ids',[33,32]),('profile',h.worker.prior.profile()),
                            ('checks',[self.gate['checks'][0],self.fake(self.q)])]:
            with self.assertRaises(ValueError):
                h.gate(dict(self.gate,**{field:value}))

    def test_real_shape(self):
        self.assertEqual(h.verify(self.doc,[self.q],self.pin),h.pin(self.doc))
        for key,value in [('tie',False),('letter','B'),('local_ns',6),('input_tokens',0),('logits',[1.,float('inf')])]:
            wrong = deepcopy(self.doc)
            wrong['calls'][0]['worker'][key] = value
            with self.assertRaises(ValueError):
                h.verify(wrong,[self.q],self.pin)

    def test_token_alias(self):
        q = h.pin('different')
        rec = self.doc['calls'][0]
        bad = dict(self.doc,order=h.pin([self.q,q]),calls=[rec,dict(rec,worker=dict(rec['worker'],question=q))])
        with self.assertRaises(ValueError):
            h.verify(bad,[self.q,q],self.pin)

    def test_reorder_or_duplicate(self):
        for order in ([self.q,self.q],[],[h.pin('other')]):
            with self.assertRaises(ValueError):
                h.verify(self.doc,order,self.pin)


if __name__=='__main__':
    unittest.main()
