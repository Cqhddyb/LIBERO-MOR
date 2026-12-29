from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import exam276 as m
from exam276 import worker,tree,policy

CONTRACT = '8bd04ef09b6627167b2612c9d8f5bc153467a031749ac4bc31bf9f89f23eee44'
PEER = 'bcc509b5a0ff861b396378ec9ac2b3f1b620d65b5e510808cc80734fd5fa250d'


class Header(unittest.TestCase):
    def test_profile(self):
        self.assertEqual(m.locked(),CONTRACT)
        self.assertEqual(m.pin(worker.profile()),PEER)
        self.assertEqual(worker.profile()['model'],worker.parent.profile()['model'])
        self.assertEqual(worker.unpack(worker.core.synthetic())[0],0)

    def test_new_only(self):
        used = set(m.sources()[1])
        for s,n in [('dev',32),('transfer',128)]:
            received = []
            def callback(stage,key,t,rgb):
                self.assertEqual(stage,2)
                self.assertNotIn(key,used); used.add(key); received.append(key)
                return 'RETRACT'
            a = m.walk(s,callback)
            self.assertEqual(len(received),n)
            self.assertEqual(received,list(a))
            self.assertEqual(len(m.transcript(s,a)),n)
            with self.assertRaises(ValueError):
                m.transcript(s,dict(a,foreign='RETRY'))

    def test_paired_histories(self):
        for s in ('dev','transfer'):
            rows = m.trials(s)
            for a,b in zip(rows[::2],rows[1::2],strict=True):
                for k in ('case','hist','rgb','prefix'):
                    self.assertEqual(a[k],b[k])
                self.assertIsNotNone(a['historical']); self.assertIsNone(b['historical'])
                self.assertNotEqual(a['base'],b['base'])
                self.assertNotIn('User clarification:',a['text'])
                self.assertIn('User clarification:',b['text'])
            for r,arm,k,t in m.probes(s):
                self.assertEqual(t.split('\n',1)[1],r['text'][len(policy.TAG):])
                if arm=='past':
                    self.assertEqual(t,r['text'].replace('clarification is','clarification was',1))
                self.assertEqual(tree.question_id(t,r['rgb']),k)

    def test_reject_old_or_unverified_grant(self):
        r,arm,k,text = next(m.probes('dev'))
        def wire(t): return tree.payload(t,bytes(2*worker.core.SIZE))[:-1]
        self.assertEqual(worker.unpack(wire(text))[0],2)
        for t in [r['text'],text.replace('"unverified"','"complete"'),text.replace('"direct"','"skill"')]:
            with self.assertRaises(ValueError): worker.unpack(wire(t))
        with self.assertRaises(ValueError): m.edit(policy.TAG+r['text'],arm)
        with self.assertRaises(ValueError): m.edit(r['text'],'current')
        with self.assertRaises(ValueError): m.walk('dev',lambda *args:'DONE')

    def test_meter(self):
        checks = m.e.skill.read(m.e.HERE/'gate.json')['checks']
        doc = dict(split='dev',protocol=CONTRACT,roster=m.old.ROSTER,calls=[],receipts=[],
                   gate=dict(profile=worker.profile(),checks=checks))
        def callback(stage,key,t,rgb):
            row = dict(question=key,answer='RETRY',packet='2'*64)
            doc['calls'].append(dict(row,stage=stage,prompt=m.sha(t.encode()),input_tokens=1,tokens=1,
                                     local_ns=2,response='3'*64))
            doc['receipts'].append(dict(row,wait_ns=3))
            return 'RETRY'
        self.assertEqual(m.walk('dev',callback),m.verify(doc))
        for key in ('repeat','wrong','past','time','unreachable'):
            d = deepcopy(doc); calls = d['calls']; receipts = d['receipts']; prior = ()
            if key=='repeat': calls[1] = calls[0]; receipts[1] = receipts[0]
            if key=='wrong': calls[0]['prompt'] = 'a'*64
            if key=='past': prior = {calls[0]['question']:'RETRACT'}
            if key=='time': receipts[1]['wait_ns'] = 1
            if key=='unreachable': calls.append(calls[0]); receipts.append(receipts[0])
            with self.subTest(key=key),self.assertRaises(ValueError): m.verify(d,prior)


if __name__=='__main__':
    unittest.main()
