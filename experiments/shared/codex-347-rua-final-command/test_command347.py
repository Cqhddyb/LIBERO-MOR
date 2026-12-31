from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import audit347 as audit
from audit347 import reader as x


class Transport(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source,cls.grids = x.controls()
        cls.doc,_,cls.receipt = audit.big.read(audit.small.HERE/'pilot')
        cls.actual = x.choices(cls.doc,cls.source,cls.grids['f32'])

    def test_no_early_change_or_substitute(self):
        for code in ('10','11','00','10+01'):
            self.assertRaises(ValueError,x.terminal_variant,'q7',code,self.source,{},[])

    def test_no_repaired_prefix(self):
        rows = deepcopy(self.source)
        changed = rows[0]['physical']
        changed['states'][1] = x.pin('different after 560')
        rows[0]['replay'] = x.pin(changed)
        ref = {('q7','01',0):dict(ref=('fresh',0),commands=changed['commands'])}
        self.assertRaisesRegex(ValueError,'pre-intervention',x.terminal_variant,'q7','01',self.source,ref,
                               [dict(result=rows[0])])

    def test_wrong_seal(self):
        self.assertRaises(ValueError,x.score,self.doc,self.receipt['plan'],x.pin('not retained'))
        self.assertRaises(ValueError,x.score,self.doc,self.receipt['plan'],self.receipt['ledger'],{},None)

    def test_changed_verdict(self):
        doc = deepcopy(self.doc)
        first = doc['records'][0]['receipt']['outcome']
        first['strict'] = not first['strict']
        self.assertRaises(ValueError,x.choices,doc,self.source,self.grids['f32'])

    def test_no_missing_position(self):
        choices = deepcopy(self.actual)
        choices.popitem()
        self.assertRaises(ValueError,x.evaluate,self.grids['f32'],choices)
        grid = deepcopy(self.grids['q7'])
        grid.popitem()
        self.assertRaises(ValueError,x.required,grid,'strict')

    def test_no_missing_or_duplicate_mode(self):
        self.assertRaises(ValueError,x.summarize,{'f32':self.grids['f32']},self.actual)
        choices = deepcopy(self.actual)
        keys = sorted(choices)
        choices[keys[0]]['index'] = choices[keys[1]]['index']
        self.assertRaises(ValueError,x.summarize,self.grids,choices)

    def test_stops_and_wrong_answers_stay(self):
        result = x.summarize(self.grids,self.actual)
        self.assertEqual((result['positions'],result['no_final_grant'],result['selected_paths']),(16,5,10))
        for row in result['rows']:
            if row['arm'] is None:
                self.assertFalse(any(v for mode in row['outcomes'].values() for v in mode.values()))
            else:
                for mode in x.MODES:
                    arm = self.grids[mode][tuple(row['position'])][row['arm']]
                    self.assertEqual(arm['strict'],row['outcomes'][mode]['strict'])

    def test_forged_third_grant(self):
        decisions = deepcopy(self.actual)
        stopped = next(v for v in decisions.values() if v['arm'] is None)
        stopped['arm'] = 'keep'
        self.assertRaises(ValueError,x.evaluate,self.grids['q7'],decisions)

    def test_opportunity_not_enough(self):
        a,b,c = {1,2,3},{2,3,4},{1}
        data = x.switch_stats(a,b,c,set())
        self.assertEqual((data['on_common']['n'],data['on_common']['loss'],data['passed_removed']),(2,0,1))
        self.assertRaises(ValueError,x.switch_stats,a,b,c,c)
        self.assertIsNone(x.switch_stats(a,set(),c,set())['changed_rate'])
        self.assertIsNone(x.switch_stats({1},{2},set(),set())['on_common']['delta'])

    def test_opportunities_not_assigned_by_success(self):
        small = x.summarize(self.grids,self.actual)
        doc,_,_ = audit.big.read(audit.PARENT/'pilot')
        big = x.summarize(self.grids,x.choices(doc,self.source,self.grids['f32']))
        self.assertEqual([len(big['metrics']['strict'][k]['required']) for k in x.MODES],[6,3,4])
        result = audit.align(small,big)
        self.assertEqual(result['strict']['q7']['gap_shift'],-2)
        big['metrics']['strict']['q7']['required'].pop()
        self.assertRaises(ValueError,audit.align,small,big)

    def test_hold_overlaps(self):
        self.assertRaises(ValueError,x.transition,[(False,1)])
        v = x.transition([(True,False),(False,True)])
        self.assertEqual((v['net'],v['gain'],v['loss']),(0,1,1))
