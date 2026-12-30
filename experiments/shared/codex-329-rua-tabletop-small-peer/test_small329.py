"""Protocol fixtures, never an inference run."""
from copy import deepcopy
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import audit329 as a
from audit329 import t,pin,codec,sha
sys.path.insert(0,str(t.HERE))
from test_tabletop322 import fixture


def fake_gate():
    checks = []
    for i in range(4):
        packet = codec.probe(i%2)
        key,text,_ = codec.unpack(packet)
        checks.append(dict(question=key,prompt=sha(text.encode()),packet=sha(packet),local_ns=i+1,
                           token_digest=pin(text),input_tokens=20,answer=codec.VALUES[i%2],
                           logits=[1.0,2.0] if i%2 else [2.0,1.0]))
    return a.small.qualify(codec,a.profile(),checks)


def fake_ledgers():
    gate = fake_gate()
    plan = a.enrollment(gate['anchor'])
    rows = [fixture(plan,i) for i in range(16)]
    ledger = dict(plan=plan,records=rows,digest=pin(rows))
    calls = []
    for row in rows:
        user = t.bridge.host.validate(row['registration'])
        for d,e in zip(row['receipt']['decisions'],row['events'],strict=True):
            _,parts = t.bridge.describe(t.bridge.host.prompt(user,d['field']),'composed','direct')
            for (_,prompt),req in zip(parts,e['calls'],strict=True):
                value = req['answer']
                calls.append(dict(question=req['question'],packet=req['packet'],answer=value,local_ns=1,
                                  prompt=sha(prompt.encode()),token_digest=pin(prompt),input_tokens=21,
                                  logits=[1.0,2.0] if value=='true' else [2.0,1.0]))
    worker = dict(gate=gate,calls=calls)
    steps = (['start','ready','host','prefixes']+['delivery_'+str(k) for k in range(16)]+['peer_exit']+
             ['replay_'+str(k) for k in range(16)]+['sealed','end'])
    r = dict(plan=pin(plan),ledger=pin(ledger),worker=pin(worker),gate=pin(gate),calls=len(calls),
             offset_ns={k:i*10**12 for i,k in enumerate(steps)})
    return ledger,worker,r


class Joined(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ledger,cls.worker,cls.receipt = fake_ledgers()
        cls.anchor = cls.worker['gate']['anchor']

    def test_minimal_bundle(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)/'peer'
            cmd = [sys.executable,'-B','-I','-S',a.__file__,'prepare',root]
            self.assertEqual(subprocess.check_output(cmd,cwd=tmp).decode().strip(),pin(a.profile()))
            self.assertEqual({f.name for f in root.iterdir()},set(a.small.NAMES))
            self.assertNotEqual(subprocess.run(cmd,cwd=tmp,capture_output=True).returncode,0)
            program = '''import sys
sys.path.insert(0,'.');import worker329 as s,codec320 as c,infer283 as b
assert b.weights()['revision']==s.REVISION and b.SNAPSHOT==s.SNAPSHOT
assert c.unpack(c.probe(1))[1]==c.PROBES[1] and 'torch' not in sys.modules
assert c.choose([1.0,1.0])=='INVALID'
print(c.pin(s.profile({k:(s.HERE/k).read_bytes() for k in s.NAMES})))'''
            out = subprocess.check_output([sys.executable,'-B','-I','-S','-c',program],cwd=root)
            self.assertEqual(out.decode().strip(),pin(a.profile()))

    def test_gate_rejects_ignored_text_or_drift(self):
        doc = self.worker['gate']
        self.assertEqual(a.gate(doc),self.anchor)
        self.assertRaises(ValueError,a.gate,doc,pin('wrong'))
        for k,v in [('token_digest',pin(0)),('logits',[3.,1.]),('answer','true'),('local_ns',0)]:
            q = deepcopy(doc['checks'])
            q[2][k] = v
            self.assertRaises(ValueError,a.small.qualify,codec,doc['profile'],q)
        self.assertRaises(ValueError,a.gate,dict(doc,profile=dict(doc['profile'],threads=9)))

    def test_independent_service_but_no_compute_claim(self):
        rec = self.receipt
        r = a.report(self.ledger,self.worker,rec,pin(rec),self.anchor)
        self.assertEqual(r['calls']['service_within_exchange_ns'],48)
        self.assertEqual(r['calls']['repeat'],8)
        self.assertIsNone(r['calls']['pure_compute_ns'])
        self.assertEqual(r['participant']['proof'],'declared')
        self.assertEqual(r['participant']['host']['positions'],16)
        self.assertRaises(ValueError,a.report,self.ledger,self.worker,rec,pin(0),self.anchor)
        self.assertRaises(ValueError,a.report,self.ledger,self.worker,rec,pin(rec),pin('x'))

    def test_repeated_calls_count_and_receipt_binding(self):
        calls = self.worker['calls']
        rows = self.ledger['records']
        self.assertRaises(ValueError,a.align,rows,calls[:-1])
        self.assertRaises(ValueError,a.align,rows,[*reversed(calls)])
        self.assertEqual(calls[0]['question'],calls[3]['question'])
        for k,v in [('packet',pin(1)),('prompt',pin(2)),('local_ns',10**12),('answer','true'),
                    ('token_digest',pin(3)),('logits',[3.,1.])]:
            altered = deepcopy(calls)
            altered[3][k] = v
            self.assertRaises(ValueError,a.align,rows,altered)

    def test_inner_and_outer_clocks_must_fit(self):
        for k,v in [('peer_exit',-1),('end',0),('start',1),('unexpected',1)]:
            r = deepcopy(self.receipt)
            r['offset_ns'][k] = v
            self.assertRaises(ValueError,a.report,self.ledger,self.worker,r,pin(r),self.anchor)


if __name__=='__main__':
    unittest.main()
