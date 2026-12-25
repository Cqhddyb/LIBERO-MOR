import json
import unittest
from copy import deepcopy
from dataclasses import replace
import rua_practice as p


class PracticeTests(unittest.TestCase):
    def test_signed_evidence_not_unverified_text(self):
        n=p.Note('practice only',('1'*64,))
        self.assertEqual(n.read(n.pin),n.text)
        self.assertEqual(n.receipt(n.pin,'Header: '+n.text,'2'*64)['note'],n.pin)
        with self.assertRaises(ValueError):replace(n,text='changed').read(n.pin)
        with self.assertRaises(ValueError):replace(n,sources=('0'*64,)).read(n.pin)
        with self.assertRaises(ValueError):replace(n,sources=n.sources*2)
        for prompt in ('no example',n.text*2):
            with self.assertRaises(ValueError):n.receipt(n.pin,prompt,'2'*64)

    def test_recount_feedback(self):
        check=json.loads((p.HERE/'experience_exam.json').read_bytes())['check']
        views,controls=p.pins(),p.bank.controls()
        def reply(j,text):
            return dict(reply=dict(query=p.worker.identity(1,text,views[0]['before']),choice=p.TOOLS[j],
                                   ms=1.,tokens=1,response='1'*64),wait_ns=1000001)
        rows=[p.practice(c,views,controls,reply) for c in p.CASES]
        s=p.report(check,rows)['summary']
        self.assertEqual((s['first_pass'],s['final_pass'],s['retries'],s['equivalent_ticks']),(2,4,2,3360))
        self.assertNotIn('PASS',p.question(p.CASES[0]))
        for key,value in [('feedback','FAIL'),('charged_ticks',0),('control',None)]:
            wrong=deepcopy(rows)
            wrong[0]['attempts'][0][key]=value
            with self.assertRaises(ValueError):p.report(check,wrong)
        with self.assertRaises(ValueError):p.freeze(0,rows[2:])
        rows[1]['attempts'].pop()
        with self.assertRaises(ValueError):p.report(check,rows)


if __name__=='__main__':unittest.main()
