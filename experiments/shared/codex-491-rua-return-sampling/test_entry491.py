"""Bit order, live receipts, secondary durations and public examples."""
from pathlib import Path
from tempfile import TemporaryDirectory
import itertools
import json
import re
import subprocess
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import reader491 as app
from read491 import api,digest,inputs
from check491 import BAD

SCRIPTS = HERE.parents[2]/'scripts'
PIN = '6a99a97906931852ac83fdd07615c90b9ca3bdb61f14db00fc829e288f446899'


def call(*args,script='vla_diag_rua.py',ok=True):
    proc = subprocess.run([sys.executable,'-B','-I','-S',str(SCRIPTS/script),*map(str,args)],
                          capture_output=True,text=True,timeout=60)
    if (proc.returncode==0)!=ok:
        raise AssertionError(proc.stderr)
    return proc.stdout


class Delivery(unittest.TestCase):
    def test_bits(self):
        self.assertEqual(api.pack10('1000000000'),b'\1\0\0\0')
        self.assertEqual(api.pack10('0000000007'),bytes.fromhex('00000038'))
        for i,x in itertools.product(range(10),'01234567'):
            seq = '0'*i+x+'0'*(9-i)
            self.assertEqual(api.unpack10(api.pack10(seq)),seq)
        for raw in (b'',b'\x01'*3,b'\0'*5,b'\0\0\0\x40',b'\0\0\0\x80',None,12):
            self.assertRaises(ValueError,api.unpack10,raw)
        for seq in ('3'*11,'3'*9,'3'*9+'8',b'0'*10):
            self.assertRaises(ValueError,api.pack10,seq)

    def test_terminal(self):
        d = api.durations(['3'*272+'4'*8])['signals']['invalid']
        self.assertEqual(d['three_to_nine']['first_seen_at_end'],1)
        self.assertEqual(d['three_to_nine']['delayed'],1)
        self.assertIsNone(api.durations([])['signals'])
        self.assertRaises(ValueError,api.durations,['3'*279])

    def test_spans(self):
        # Independent regex runs and intersection with tick sets, all source rows and orders.
        plans,rows,_ = inputs()
        result = app.example()
        for name,plan in plans.items():
            bank = {r['arm']:r for r in rows[name]}
            for i,order in enumerate(('sentence','reverse')):
                cols = [bank[c[order]]['events'][c['targets'][i]][280:] for c in plan['cases']]
                for key,invalid in BAD.items():
                    runs = [set(range(m.start()+281,m.end()+281)) for s in cols for m in re.finditer('['+invalid+']+',s)]
                    actual = result[name]['duration_by_order'][order]['signals'][key]
                    for label,lo,hi in [('one',1,1),('two',2,2),('three_to_nine',3,9),('ten_or_more',10,280)]:
                        group = [s for s in runs if lo<=len(s)<=hi]
                        hits = [min(s&set(range(290,561,10)),default=None) for s in group]
                        ok = sum(t==min(s) for s,t in zip(group,hits))
                        self.assertEqual(actual[label],dict(runs=len(group),missed=hits.count(None),on_time=ok,
                            delayed=len(group)-hits.count(None)-ok,first_seen_at_end=hits.count(560)))

    def test_entry(self):
        with TemporaryDirectory() as tmp:
            out = Path(tmp)/'result.json'
            cmd = ['example','return-sampling','--out',out,'--text']
            text = call(*cmd)
            doc = api.paired.read(out)
            self.assertEqual(digest(doc),PIN)
            self.assertEqual(text,app.text_card(doc)+'\n')
            self.assertIn('38 / 77',text)
            call(*cmd,ok=False)
            call('example','return-sampling','--pairs-zip',out,ok=False)
            call('list','return-sampling',ok=False)

    def test_portable(self):
        plan,rows,_ = inputs()
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            api.paired.write(folder/'plan.json',plan['active'])
            api.paired.write(folder/'returns.json',rows['active'])
            script = 'vla_diag_rua_return_sampling.py'
            result = json.loads(call(folder,'--pin',digest(plan['active']),script=script))
            self.assertEqual(result,app.example()['active'])
            call(folder,'--pin','0'*64,script=script,ok=False)


if __name__=='__main__':
    unittest.main()
