from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

HERE = Path(__file__).resolve().parent
SCRIPTS = HERE.parents[2]/'scripts'
sys.path[:0] = [str(SCRIPTS),str(HERE)]
import vla_diag_rua_queue_audit as q
from portable497 import data, example


def sample():
    plan = dict(schema=q.SCHEMA,clock='common',service='a'*64,slots=2,
                sessions=[dict(id=x,step_ns=10,ticks=6) for x in ('a','b','c')])
    def row(i,slot,queued,entered,released):
        call = dict(index=0,slot=slot,start=0,queued=queued,acquired=entered,invoke=entered+1,
                    reply=released-1,released=released,end=released+1)
        return dict(id=i,first_ns=10,ticks='HWHWHW',requests=1,calls=[call],clock='common')
    return plan,[row('a',0,1,1,40),row('b',1,15,20,50),row('c',0,10,40,60)]


def audit(plan,rows):
    raw = data(plan)
    pin = sha256(raw).hexdigest()
    ledger = data(dict(plan=pin,sessions=rows))
    return q.audit(raw,pin,ledger,sha256(ledger).hexdigest())


class Portable(unittest.TestCase):
    def test_deadlines_not_wait_duration(self):
        plan,rows = sample()
        report = audit(plan,list(reversed(rows)))
        c = report['sessions'][2]
        self.assertEqual(c['busy_deadlines'],[[2,0,'W'],[3,0,'H']])
        self.assertEqual(c['held'],dict(queue_busy=1,queue_unconfirmed=1,worker=1,upper_other=0,outside=0))
        self.assertEqual(c['written']['queue_busy'],1)
        self.assertEqual(c['written']['upper_other'],2)
        self.assertIsNone(report['policy_score'])
        self.assertEqual(c['queue_ns'],30)

    def test_full_epoch_not_relative(self):
        plan,rows = sample()
        rows[2]['first_ns'] += 100
        self.assertEqual(audit(plan,rows)['sessions'][2]['busy_deadlines'],[])

    def test_short_trace_or_unknown_is_not_a_failure(self):
        for key,v in [('requests',0),('requests',True),('id','b'),('ticks','HWHW?W'),('ticks','HWH'),
                      ('first_ns',-1),('clock','different'),('ticks','HHWWWWH')]:
            with self.subTest(key=key):
                plan,rows = sample()
                rows[2][key] = v
                with self.assertRaises(ValueError):
                    audit(plan,rows)

    def test_withdrawn_or_colliding_call(self):
        for key,v in [('index',2),('slot',0.0),('slot',2),('queued',41),('acquired',39),
                      ('invoke',59),('reply',-1),('released',70),('end',True)]:
            with self.subTest(key=key):
                plan,rows = sample()
                rows[2]['calls'][0][key] = v
                with self.assertRaises(ValueError):
                    audit(plan,rows)

    def test_overlapping_calls_same_lane(self):
        plan,rows = sample()
        rows[1].update(calls=[],requests=0)
        a = rows[0]
        a['calls'].append(dict(a['calls'][0],slot=1,index=1))
        a['requests'] = 2
        with self.assertRaisesRegex(ValueError,'time order'):
            audit(plan,rows)

    def test_zero_questions_and_zero_hold(self):
        plan,rows = sample()
        for v in rows:
            v.update(calls=[],requests=0,ticks='W'*6)
        d = audit(plan,rows)['totals']
        self.assertEqual(d['written']['outside'],18)
        self.assertEqual(sum(d['held'].values()),0)

    def test_missing_lane_and_altered_budget(self):
        plan,rows = sample()
        with self.assertRaises(ValueError):
            audit(plan,rows[1:])
        plan['sessions'][2]['step_ns'] = 0
        with self.assertRaises(ValueError):
            audit(plan,rows)

    def test_duplicate_and_wrong_seal(self):
        raw = b'{"clock":1,"clock":2}'
        with self.assertRaisesRegex(ValueError,'duplicate'):
            q.load(raw,sha256(raw).hexdigest())
        with self.assertRaisesRegex(ValueError,'digest'):
            q.load(raw,b'0'*64)
        (plan,ledger),report = example(1)
        proof = json.loads(ledger)
        proof['plan'] = 'd'*64
        altered = data(proof)
        with self.assertRaisesRegex(ValueError,'plan pin'):
            q.audit(plan,report['plan'],altered,sha256(altered).hexdigest())

    def test_measured_receivers(self):
        for slots,busy,holds in [(3,0,15),(1,9,27)]:
            _,doc = example(slots)
            self.assertEqual(doc['totals']['held']['queue_busy'],busy)
            self.assertEqual(sum(doc['totals']['held'].values()),holds)
            self.assertEqual(sum(doc['totals']['written'].values()),840-holds)

    def test_new_directories_only(self):
        def run(*args):
            return subprocess.run([sys.executable,'-B','-I','-S',SCRIPTS/'vla_diag_rua.py','queue-audit',*args],
                                  text=True,capture_output=True)
        with TemporaryDirectory() as parent:
            folder = Path(parent)/'example'
            first = run('--example','1','--export',folder)
            self.assertEqual(first.returncode,0,first.stderr)
            ref = json.loads(first.stdout)
            ref.pop('fixture')
            args = ('--plan',folder/'plan.json','--pin',ref['plan'],'--ledger',folder/'ledger.json',
                    '--seal',ref['ledger'],'--out',folder/'report.json','--text')
            second = run(*args)
            self.assertEqual(second.returncode,0,second.stderr)
            self.assertIn('held 9 0 0 10 8',second.stdout)
            self.assertNotEqual(run(*args).returncode,0)
            self.assertNotEqual(run('--example','3','--export',folder).returncode,0)
            self.assertEqual(json.loads((folder/'report.json').read_bytes()),ref)
            self.assertNotEqual(run('--example','1','--pin',ref['plan']).returncode,0)


if __name__=='__main__':
    unittest.main()
