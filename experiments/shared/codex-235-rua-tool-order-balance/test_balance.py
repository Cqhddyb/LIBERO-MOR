import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import actions235 as a
from actions235 import score as s


class Balance(unittest.TestCase):
    def test_six_distinguishes_position_and_action(self):
        x = s.response_profile([['SAME']*6, [order[1] for order in s.menu.ORDERS], ['INVALID']*6])
        self.assertEqual((x['inputs'],x['resolved'],x['neither']),(3,2,0))
        self.assertEqual(x['fixed_position'],{'2':1})
        self.assertEqual(x['fixed_action'],{'SAME':1})
        for v in x['swaps'].values():
            self.assertEqual((v['resolved'],v['changed']),(2,1))

    def test_incomplete_wire(self):
        qs = {'a'*64:None,'b'*64:None}
        pins = {'a'*64:'1'*64,'b'*64:'2'*64}
        row = dict(question='a'*64,answer='HOLD',packet='1'*64,wait_ns=123)
        for other in [row, dict(row,question='b'*64),dict(row,question='b'*64,packet='2'*64,wait_ns=True)]:
            with self.assertRaises(ValueError):
                s.answers(qs,pins,[row,other])
        with self.assertRaises(ValueError):
            s.answers(qs,pins,[row])

    def test_effects_cancel_with_equal_totals(self):
        def arm(q,c):
            return dict(strict=q,supported=q,calls=c)
        forks = {k:dict(hold=arm(flag,0),a=arm(not flag,24),b=arm(not flag,28),source=k)
                 for k,flag in [('a',True),('b',False)]}
        choices = {n:dict.fromkeys(forks,'hold') for n in s.NAMES}
        choices[s.NAMES[3]] = dict.fromkeys(forks,'same')
        x = s.project(forks,choices)
        self.assertEqual(x['swaps']['HOLD'],dict(changed=2,gains=1,losses=1,calls_delta=52))
        self.assertEqual(x['across_orders']['mixed'],2)
        choices[s.NAMES[3]]['a'] = 'invalid'
        x = s.project(forks,choices)
        self.assertIsNone(x['per_menu'][s.NAMES[3]])
        self.assertIsNone(x['swaps']['HOLD'])
        self.assertIsNone(x['across_orders'])
        del choices[s.NAMES[3]]['a']
        with self.assertRaises(ValueError):
            s.project(forks,choices)

    def test_real_process_wiring(self):
        def cli(*args):
            return subprocess.check_output([sys.executable,'-B','-I','-S',s.__file__,*args]).decode().strip()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            folder = root/'data'
            s.returns.demo(folder)
            p = folder/'pairs.json'
            doc = s.returns.read(p)
            for item in doc['pairs'][0]:
                item['horizon'] = 280
            p.write_bytes(s.returns.encode(doc))
            pin = cli('freeze',folder)
            worker = a.HERE/'first235.py'
            cli('run',folder,'--pin',pin,'--out',root/'out','--worker',sys.executable,'-B','-I','-S',worker)
            cli('score',folder,'--pin',pin,'--out',root/'audit','--answers',root/'out/session/answers.json')
            data = s.returns.read(root/'out/card.json')
            self.assertEqual(data,s.returns.read(root/'audit/card.json'))
            self.assertEqual((data['questions'],data['real']['fixed_position'],data['gray']['fixed_position']),
                             (18,{'1':2},{'1':1}))
            self.assertFalse(data['real']['fixed_action'])
            self.assertTrue(all(v['changed']==0 for v in data['real']['swaps'].values()))
