"""In-memory historical recount only. Never contacts the worker or opens any new question."""
from copy import deepcopy
import unittest

import actions237 as host
import independent237 as audit
import parity237 as prior


class Accounting(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.old = prior.prior()
        original = prior.source.previous.prior.roster()
        cls.manifest = dict(schema=host.api.panel.UNLABELLED,
            returns=[{k:r[k] for k in ('motion','instruction','horizon','rgb')} for pair in original['pairs'] for r in pair])

    def panel(self,manifest=None,**change):
        old = self.old
        args = dict(packets=old['packets'],rows=old['answers'],calls=old['calls'],reused=set(old['answers']))
        return host.panel(manifest or self.manifest,**(args|change))

    def test_standalone_recounts_all_fields_and_receipts(self):
        report = self.panel()
        self.assertEqual(host.pin(report),host.pin(audit.history()))
        self.assertEqual(report['new'],dict(questions=0,host_ns=0,worker_ns=0))
        self.assertEqual(report['historical']['questions'],354)
        self.assertIsNone(report['actions']['physical_score'])
        self.assertEqual(self.panel(reused=set())['new'],report['historical'])

    def test_remove_pairs_recount_shared_gray(self):
        ids = list(range(len(self.manifest['returns'])))
        kept = host.subset(self.manifest,ids,{0,1})
        self.assertEqual(kept['returns'],self.manifest['returns'][2:])
        first = dict(self.manifest,returns=self.manifest['returns'][:2])
        self.assertEqual(self.panel(first)['historical']['questions'],18)
        duplicate = deepcopy(first)
        duplicate['returns'][1]['rgb'] = first['returns'][0]['rgb']
        self.assertEqual(self.panel(duplicate)['historical']['questions'],12)
        self.assertRaises(ValueError,host.subset,self.manifest,ids,{0})
        self.assertRaises(ValueError,host.subset,self.manifest,ids,set(ids))
        self.assertRaises(ValueError,host.subset,self.manifest,ids[::-1],{0,1})

    def test_no_implicit_savings_on_invalid_decisions(self):
        words = ['SAME','SWITCH','HOLD','HOLD','HOLD','INVALID']
        rule = ['HOLD','SAME','SWITCH','HOLD','INVALID','HOLD']
        counts = host.api.contrasts(words,words,rule)
        self.assertEqual(counts['vs_rule'],dict(resolved=4,changed=3,saved=1,added=1,changed_controller=1))
        self.assertEqual(counts['retries'],2)
        self.assertEqual(audit.consensus(words),('INVALID',False))
        self.assertEqual(audit.consensus(words[:5]+['SWITCH']),('HOLD',True))
        self.assertEqual(audit.consensus(words[:5]+['HOLD']),('HOLD',False))

    def test_nested_clocks_and_packet_binding(self):
        k = next(iter(self.old['answers']))
        rows = self.old['answers']
        calls = self.old['calls']
        for edit in [dict(local_ns=True),dict(local_ns=rows[k]['wait_ns']+1),dict(packet='0'*64),dict(answer='other')]:
            self.assertRaises(ValueError,self.panel,calls=calls|{k:dict(calls[k],**edit)})
        self.assertRaises(ValueError,self.panel,rows={q:r for q,r in rows.items() if q!=k})
        self.assertRaises(ValueError,audit.add,{k:None},dict(rows=[rows[k]],calls=[calls[k]]))
