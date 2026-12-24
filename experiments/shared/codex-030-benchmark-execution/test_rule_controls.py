"""Synthetic and prior-ledger tests. No model, hidden answers or simulator files required."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import rule_controls as audit
import vla_diag_rulecheck as r


def responses(fn):
    return [dict(id=k,answer=fn(h,t)) for k,(_,_,h,t,_) in r.grid().items()]


def fixture(size):
    vlm,paths,old = audit.prior(size)
    doc = dict(schema=audit.SCHEMA,vlm=vlm,source_sha256=audit.PINS[size],
               questions_sha256=audit.QUESTIONS_SHA,contexts={})
    for rgb in (audit.GRAY,*paths):
        attempts = []
        for key,x in sorted(r.grid().items()):
            req = r.sha(r.packet(x[-1])) if rgb==audit.GRAY else r.sha((rgb+key).encode())
            attempts.append([key,req,'PLATE',r.sha(b'PLATE')])
        doc['contexts'][rgb] = dict(attempts=attempts,controls=[old[rgb,q] for q in audit.CONTROL])
    return doc


class RuleControls(unittest.TestCase):
    def test_questions_and_scoring(self):
        path = HERE.parents[2]/'scripts/vla_diag_rulecheck.py'
        doc = json.loads(subprocess.check_output([sys.executable,str(path),'questions']))
        self.assertEqual(r.sha(audit.canonical(doc).encode()),audit.QUESTIONS_SHA)
        self.assertEqual(len(doc['requests']),16)
        for record in doc['requests']:
            self.assertEqual(set(record),{'id','state'})
            self.assertEqual(record['state'],r.state(r.grid()[record['id']][-1]))
            self.assertNotIn('answer',record)
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp)/'answers.json'
            f.write_text(json.dumps(responses(lambda h,t:t if h else r.other(t))),encoding='utf8')
            out = json.loads(subprocess.check_output([sys.executable,str(path),'score',str(f)]))
            self.assertEqual(out['full_quartets'],r.fraction(4,4))
            self.assertEqual(out['pairs']['rule']['both_correct'],r.fraction(8,8))
            self.assertEqual(out['pairs']['assumption']['both_correct'],r.fraction(8,8))

    def test_order_and_response_are_not_accuracy(self):
        for label,fn in [('always_plate',lambda h,t:'PLATE'),('always_stove',lambda h,t:'STOVE'),
                         ('rule_only',lambda h,t:t),('assumption_only',lambda h,t:'PLATE' if h else 'STOVE')]:
            out = r.summarize([responses(fn)])
            self.assertEqual(out['correct'],r.fraction(8,16))
            self.assertEqual(out['patterns'][label],4)
            self.assertEqual(out['full_quartets']['k'],0)
        out = r.summarize([responses(lambda h,t:r.other(t) if h else t)])
        self.assertEqual(out['patterns']['inverted'],4)
        for d in out['pairs'].values():
            self.assertEqual((d['changed']['k'],d['both_correct']['k']),(8,0))

    def test_illegal_reply_and_missing_request_differ(self):
        rows = responses(lambda h,t:t if h else r.other(t))
        rows[0]['answer'] = 'PLATE or STOVE'
        d = r.summarize([rows])
        self.assertEqual((d['correct']['n'],d['rejected'],d['patterns']['invalid']),(16,1,1))
        for bad in [rows[:-1],rows[:-1]+[rows[0]]]:
            with self.assertRaises(ValueError):
                r.summarize([bad])

    def test_same_real_background_and_replay_queries(self):
        data = [fixture(s) for s in audit.PINS]
        for report in audit.compare(*data):
            self.assertEqual((report['controls'],report['physical_runs']),(24,0))
            self.assertEqual(report['stored_rgb']['full_quartets']['n'],28)
        a = data[1]['contexts'][audit.GRAY]
        a['controls'][0][1] = 'f'*64
        with self.assertRaisesRegex(ValueError,'anchor'):
            audit.verify(data[1],'8b')
        a = data[0]['contexts'][audit.GRAY]
        a['attempts'][0][1] = '0'*64
        with self.assertRaisesRegex(ValueError,'Gray prompt'):
            audit.verify(data[0],'2b')

    def test_reject_mismatched_stored_context(self):
        a,b = fixture('2b'),fixture('8b')
        key = next(k for k in b['contexts'] if k!=audit.GRAY)
        b['contexts'][key]['attempts'][0][1] = '0'*64
        with self.assertRaisesRegex(ValueError,'Unmatched'):
            audit.compare(a,b)
        del b['contexts'][key]
        with self.assertRaisesRegex(ValueError,'Background'):
            audit.verify(b,'8b')
