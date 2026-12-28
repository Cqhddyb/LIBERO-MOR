"""Synthetic interface checks, never simulator, model or benchmark results."""
from copy import deepcopy
from itertools import product
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent/'codex-203-rua-unlabelled-handbacks'),str(HERE.parents[2]/'scripts')]
import example203
import vla_diag_rua_unselected as s


class TestSix(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.src = self.root/'demo'
        example203.demo(self.src)
        self.man = s.read(self.src/'returns.json')
        self.pin, self.qs, cells = s.register(self.man)
        self.cell = cells[0]
        pixels = s.balance.returns.load_pixels(self.src, self.qs)
        self.pins = {k:s.api.digest(s.api.payload(q,pixels)[:-1]) for k,q in self.qs.items()}
        self.rows = [dict(question=k,packet=v,answer='SAME',wait_ns=10) for k,v in self.pins.items()]

    def test_all_ballots_including_invalid(self):
        for seq in product((*s.menu.WORDS,'INVALID'),repeat=6):
            major = [w for w in s.menu.WORDS if seq.count(w) >= 4]
            result = ('INVALID',False) if 'INVALID' in seq else ((major[0],False) if major else ('HOLD',True))
            self.assertEqual(s.vote(seq),result)

    def test_unlabelled_dedup_keeps_distinct_returns(self):
        other = deepcopy(self.man)
        other['returns'].append(dict(other['returns'][0],motion='a'*64))
        pin,qs,_ = s.register(other)
        self.assertNotEqual(pin,self.pin)
        self.assertEqual(qs,self.qs)
        report = s.tally(other,self.pins,self.rows[::-1])
        self.assertEqual((report['returns'],report['unique_observed'],report['questions']),(2,1,12))
        self.assertEqual(report['observed']['fixed_action'],{'SAME':2})
        self.assertEqual(report['gray']['fixed_action'],{'SAME':1})
        self.assertEqual(report['recorded_wait_ns'],120)
        other['returns'][1]['rgb'] = other['returns'][1]['rgb'][::-1]
        self.assertEqual(len(s.register(other)[1]),18)
        other['returns'][0]['label'] = False
        self.assertRaises(ValueError,s.register,other)

    def test_exact_rotation_and_swaps(self):
        same = s.panel.unlabelled_grid(self.man)[1]
        self.assertEqual({k:self.qs[k] for k in same},same)
        for (view,i),k in self.cell.items():
            self.assertTrue(self.qs[k]['text'].endswith(s.menu.ending(s.menu.ORDERS[i])))
            self.assertEqual(self.qs[k]['rgb'],self.qs[self.cell[view,i%3]]['rgb'])

    def test_no_imputation(self):
        for r in self.rows:
            if r['question']==self.cell['observed',0]:
                r['answer'] = 'INVALID'
        doc = s.tally(self.man,self.pins,self.rows)
        self.assertEqual(doc['fallbacks'],0)
        self.assertEqual(doc['menus'][s.RULE]['actions'],{'INVALID':1})
        self.assertEqual(doc['menus'][s.NAMES[0]]['vs_gray']['resolved'],0)
        self.assertEqual(doc['menus'][s.NAMES[1]]['vs_gray']['resolved'],1)
        self.assertIsNone(doc['physical_score'])
        for bad in (self.rows[:-1],self.rows[1:]+[self.rows[1]],self.rows[1:]+[dict(self.rows[0],wait_ns=False)],
                    self.rows[1:]+[dict(self.rows[0],packet='0'*64)]):
            self.assertRaises(ValueError,s.tally,self.man,self.pins,bad)

    def test_paired_cost_outcomes_cannot_cancel(self):
        def arm(flag,calls):
            return dict(strict=flag,supported=flag,calls=calls)
        starts = [dict(a='A',b='B')]
        out = {k.upper():dict(source=k,hold=arm(flag,0),a=arm(not flag,24),b=arm(not flag,28))
               for k,flag in [('a',True),('b',False)]}
        acts = {m:dict.fromkeys(out,'same') for m in (*s.NAMES,s.RULE)}
        result = s.project(out,starts,acts)['policies']
        self.assertEqual(result[s.RULE]['strict']['by_start'],{'lost/gained':1})
        self.assertEqual(result[s.RULE]['strict']['successes'],result['hold']['strict']['successes'])
        self.assertEqual(result[s.RULE]['skill_calls'],52)
        self.assertRaises(ValueError,s.project,out,[dict(a='B',b='A')],acts)
        acts[s.NAMES[0]]['A'] = 'invalid'
        self.assertRaises(ValueError,s.project,out,starts,acts)
        acts[s.RULE]['A'] = 'invalid'
        result = s.project(out,starts,acts)['policies']
        self.assertIsNone(result[s.RULE])
        self.assertIsNone(result[s.NAMES[0]])
        self.assertEqual(result[s.NAMES[1]]['retries'],2)

    def test_real_process_always_first(self):
        def command(*args):
            return subprocess.check_output([sys.executable,'-B','-I','-S',s.__file__,*args],timeout=35).strip()
        pin = command('freeze',self.src).decode()
        self.assertEqual(pin,self.pin)
        folder = self.root/'run'
        worker = HERE.parent/'codex-235-rua-tool-order-balance'/'first235.py'
        command('run',self.src,'--pin',pin,'--out',folder,'--worker',sys.executable,'-I','-S',worker)
        command('score',self.src,'--pin',pin,'--out',self.root/'audit','--answers',folder/'session/answers.json')
        doc = s.read(folder/'card.json')
        self.assertEqual(doc,s.read(self.root/'audit/card.json'))
        self.assertEqual(doc['observed']['fixed_position'],{'1':1})
        self.assertEqual(doc['fallbacks'],1)
        self.assertEqual(doc['menus'][s.RULE]['actions'],{'HOLD':1})


if __name__=='__main__':
    unittest.main()
