from copy import deepcopy
import json
import unittest
from audit import HERE, panel, summary


class Audit(unittest.TestCase):
    def test_no_denominator_for_invalid(self):
        p = panel([dict(normal=dict(init=1, a='INVALID'),fault=dict(a='INVALID'), branches={},
                        strict=dict(RETRY=True,RETRACT=False))], 'a')
        self.assertIsNone(p['legal_change']['rate'])
        self.assertIsNone(p['fault_lookup_strict']['rate'])
        self.assertEqual(p['both_correct']['d'],1)

    def test_ledger_and_negative_controls(self):
        doc = json.loads((HERE/'decisions.json').read_bytes())
        self.assertEqual(summary(doc),json.loads((HERE/'card.json').read_bytes()))
        for op in ('missing','answer','arm'):
            bad = deepcopy(doc)
            first = next(iter(bad['calls']))
            if op == 'missing':
                bad['calls'].pop(first)
            elif op == 'answer':
                r = bad['calls'][first]['reply']
                r['choice'] = 'RETRACT' if r['choice']=='RETRY' else 'RETRY'
            else:
                bad['inputs'][0]['arm'] = 'swap_opening'
            with self.assertRaises(ValueError):
                summary(bad)
