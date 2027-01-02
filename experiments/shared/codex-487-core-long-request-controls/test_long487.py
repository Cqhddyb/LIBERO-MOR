from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import long487 as h


class History(unittest.TestCase):
    def test_full(self):
        d = h.build()
        self.assertEqual(h.encode(d), h.encode(h.read(h.HERE/'history.json')))
        for k,task in d['tasks'].items():
            self.assertEqual(task['consumer_totals'][h.B]['goal'], 0)
            self.assertEqual(task['consumer_totals'][h.B]['touch'], 0 if k==h.OVEN else 45)
            self.assertIsNone(task['models']['intact_zero'][h.B])
            self.assertIsNone(task['models']['intact_zero'][h.A]['relaxed'])

    def test_instruction_and_predicates(self):
        eps = h.audit486.raw_inputs()[0]
        for task in (h.OVEN,h.PLATES):
            path, rows, init = h.source(task, eps)
            self.assertEqual(len(init),5)
            sections = h.parse_bddl_sections(path.read_text(encoding='utf-8'))
            for key in ('instruction','goal_predicates','primary_targets','seed'):
                changed = deepcopy(rows)
                changed[h.B,4][key] = rows[h.A,4][key] if key!='seed' else 99
                with self.assertRaises(ValueError):
                    h.match(task,changed,sections)
            sections[':goal'][0].pop()
            with self.assertRaises(ValueError):
                h.match(task,rows,sections)

    def test_unknown_not_failure(self):
        row = [None]*4 + [None,0,False,False,None]
        flags = h.bits({'max_steps':520, 'probe':'s0'}, row, '0', None)
        self.assertIsNone(h.line([flags]*5)['relaxed'])
        fake = list(flags)
        fake[-1] = False
        with self.assertRaises(ValueError):
            h.line([flags]*4+[fake])
        with self.assertRaises(ValueError):
            h.bits({'max_steps':520, 'probe':'s0'}, row, '1', None)
