import gzip
import json
import unittest

import card158 as c
from card158 import panel
import example158


class LogPanel(unittest.TestCase):
    def test_control_from_visible_text(self):
        spec, texts = c.f.build()
        answers = {k:example158.decide(t,None,None) for k,t in texts.items()}
        self.assertEqual(panel.transcript(answers),panel.control('match_only'))
        result = panel.score(panel.transcript(answers))['transfer']
        self.assertEqual((result['invariant'],result['all_correct']), (0,0))
        for axis in ('package','destination'):
            self.assertEqual(result['field_switches'][axis]['switched'],32)

    def test_no_partial_or_mixed_submission(self):
        d = panel.control('FAILED')
        self.assertRaises(ValueError,panel.score,dict(d,schema=panel.terminal.SCHEMA))
        self.assertRaises(ValueError,panel.score,dict(d,roster=panel.terminal.PIN))
        self.assertRaises(ValueError,panel.score,dict(d,gold=True))
        k = next(iter(d['answers']))
        d['answers'][k] = 'RETRY'
        self.assertRaises(ValueError,panel.score,d)
        del d['answers'][k]
        self.assertRaises(ValueError,panel.score,d)

    def test_no_positive_inference_from_invariance(self):
        for value,n in (('DONE',15),('FAILED',17),('INVALID',0)):
            s = panel.score(panel.control(value))['transfer']
            self.assertEqual((s['conditions'],s['distinct_views'],s['wrong_route']), (32,24,12))
            self.assertEqual((s['invariant'],s['all_correct']), (32,n))
            self.assertEqual(s['any_invalid'], 32 if value=='INVALID' else 0)
            self.assertEqual(s['field_switches']['package']['any_legal_edge'], 0 if value=='INVALID' else 32)

    def test_two_edges_only_one_condition(self):
        summary = panel.summarize([(True,dict(MM='DONE', MX='DONE', XM='FAILED', XX='FAILED'))])
        self.assertEqual(summary['field_switches']['package']['switched'],1)
        self.assertEqual(summary['field_switches']['destination']['switched'],0)
        self.assertEqual(sum(e['losses'] for e in summary['matched_to_crossed']['package'].values()),2)

    def test_checked_bindings(self):
        public = c.check()
        self.assertEqual((public['new_physical_trials'],public['new_model_calls']),(0,160))
        for key,n in (('dev',8),('transfer',32)):
            main = public['model'][key]
            for m in ('all_correct','conditions','invariant','any_invalid'):
                self.assertEqual(main[m],main['positive'][m]+main['negative'][m])
            for metric in main['by_display'].values():
                self.assertEqual(metric['opportunities'],n)
        rest = json.loads(gzip.decompress((c.HERE/'rest.json.gz').read_bytes()))
        rest['receipts'][0]['wait_ns'] = 0
        self.assertRaises(ValueError,c.build,rest)
        self.assertRaises(ValueError,c.x.verify,'rest',rest)
