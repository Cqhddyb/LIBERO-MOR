"""Synthetic 2B and 8B identities only; no dependency on pilot results."""
from copy import deepcopy
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import pairs330 as pair
from pairs330 import big, small, pin
import test_small329 as fx


def examples():
    left = fx.fake_ledgers()
    worker = deepcopy(left[1])
    gate = worker['gate'] = small.small.qualify(big.codec,big.profile(),worker['gate']['checks'])
    plan = big.enrollment(gate['anchor'])
    rows = [fx.fixture(plan,i) for i in range(16)]
    ledger = dict(plan=plan,records=rows,digest=pin(rows))
    receipt = dict(left[2],plan=pin(plan),ledger=pin(ledger),worker=pin(worker),gate=pin(gate))
    return left,(ledger,worker,receipt)


class Paired(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.small,cls.large = examples()

    def test_bundle_preserves_runtime(self):
        original = small.profile()
        new = big.profile()
        keys = set(original)-{'schema','snapshot','sources','revision'}
        self.assertTrue(all(new[k]==original[k] for k in keys))
        self.assertEqual(original['sources']['codec320.py'],new['sources']['codec320.py'])
        self.assertNotEqual(new['snapshot'],original['snapshot'])
        with tempfile.TemporaryDirectory() as d:
            dest = Path(d)/'worker'
            text = subprocess.check_output([sys.executable,'-B','-I','-S',big.__file__,'prepare',dest])
            self.assertEqual(text.decode().strip(),pin(new))
            code = '''import sys
sys.path.insert(0,'.');import worker329 as w,codec320 as c,infer283 as b
assert w.SNAPSHOT==b.SNAPSHOT and b.weights()['revision']==w.REVISION
assert len(b.weights()['files'])==14 and 'torch' not in sys.modules
print(c.pin(w.profile({k:(w.HERE/k).read_bytes() for k in w.NAMES})))'''
            out = subprocess.check_output([sys.executable,'-B','-I','-S','-c',code],cwd=dest)
            self.assertEqual(out,text)

    def compare(self,x,y):
        return pair.compare(x,y,pin(x[2]),pin(y[2]),x[1]['gate']['anchor'],y[1]['gate']['anchor'])

    def test_full_synthetic_join(self):
        result = self.compare(self.small,self.large)
        self.assertEqual(result['position_pairs']['strict'],dict(n=16,small=6,large=6,both=6,gain=0,loss=0,neither=10))
        self.assertEqual(result['same_instruction_required']['strict']['both_correct_and_completed']['n'],6)
        self.assertEqual(result['same_instruction_required']['witnessed']['both_correct_and_completed']['n'],4)
        self.assertEqual(result['calls']['location']['partition']['same_input'],16)
        self.assertEqual(result['calls']['second_to_basket']['matched_service_ns'],[16,16])

    def test_wrong_role_and_gate(self):
        for x,y in [(self.large,self.small),(self.small,self.small),(self.large,self.large)]:
            self.assertRaises(ValueError,self.compare,x,y)
        self.assertRaises(ValueError,big.gate,self.small[1]['gate'])
        self.assertRaises(ValueError,small.gate,self.large[1]['gate'])
        self.assertRaises(ValueError,big.gate,self.large[1]['gate'],pin('altered'))

    def test_conditional_matching(self):
        x = pair.call_grid(*self.small[:2])
        y = pair.call_grid(*self.large[:2])
        k = 'second_to_basket'
        del x[0,k],y[1,k],x[2,k],y[2,k]
        y[3,k] = dict(y[3,k],packet=pin(0),question=pin(1))
        match = pair.matched(x,y,k)
        self.assertEqual(match['partition'],dict(neither_asked=1,only_small=1,only_large=1,different_input=1,same_input=12))
        self.assertEqual(sum(match['matched_answers'].values()),12)
        self.assertEqual(match['matched_service_ns'],[12,12])
        self.assertIsNone(pair.matched({}, {},k)['matched_service_ns'])
        y[4,k] = dict(y[4,k],token_digest=pin('wrong'))
        self.assertRaises(ValueError,pair.matched,x,y,k)
        del x[0,'intent']
        self.assertRaises(ValueError,pair.matched,x,y,'intent')
        y[0,'location'] = dict(y[0,'location'],packet=pin(3),question=pin(4))
        self.assertRaises(ValueError,pair.matched,x,y,'location')

    def test_scorecard_and_unknown_counts(self):
        import card330
        doc = self.compare(self.small,self.large)
        raw = card330.svg(doc)
        root = card330.ET.fromstring(raw)
        self.assertIn(pin(doc)[:16],raw.decode('utf8'))
        self.assertNotIn('script',raw.decode('utf8'))
        self.assertEqual(root.attrib['role'],'img')
        self.assertIn('6 / 16',raw.decode('utf8'))
        changed = deepcopy(doc)
        changed['position_pairs']['strict']['both'] += 1
        self.assertRaises(ValueError,card330.svg,changed)
        doc['calls']['second_to_basket']['partition']['different_input'] += 1
        self.assertRaises(ValueError,card330.svg,doc)

    def test_gross_transitions(self):
        d = pair.transition([(True,False),(False,True),(True,True),(False,False),(False,True)])
        self.assertEqual(d,dict(n=5,both=1,gain=2,loss=1,neither=1,small=2,large=3))
        self.assertRaises(ValueError,pair.transition,[(0,True)])


if __name__=='__main__':
    unittest.main()
