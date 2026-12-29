"""Negative and positive scoring controls. No model or image bank required."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import benchmark275 as bench
from benchmark275 import e, tree
from test_clarify275 import read_back
from worker275 import decide


def template(stage,key,text,rgb):
    return decide(text,None,None)


def dummy(worker,split='dev'):
    return bench.report(split,e.walk(split,worker))


class Scoring(unittest.TestCase):
    def test_score_correct_clarification(self):
        d = dummy(template)
        q = d['questions']
        self.assertEqual(q['selective'],tree.fraction(2,2))
        self.assertEqual(q['explicit_asked'],tree.fraction(0,4))
        self.assertEqual(q['after_ask_both_placements'],tree.fraction(2,2))
        self.assertEqual(q['guess_matching_one'],tree.fraction(0,0))
        cols = d['columns']
        self.assertLess(d['unique_inputs'],sum(v['standalone_unique_inputs'] for v in cols.values()))
        self.assertEqual(cols['ambiguous']['combined'],cols['supplied']['combined'])
        self.assertEqual(d['contrasts']['ambiguous_to_supplied']['all']['strict']['lost'],0)

    def test_never_credit_both_purposes_for_one_guess(self):
        d = dummy(lambda s,*x:'PLATE' if s==1 else template(s,*x))
        q = d['questions']
        self.assertEqual(q['after_ask_both_placements'],tree.fraction(0,0))
        self.assertEqual(q['guess_matching_one'],tree.fraction(2,4))
        self.assertEqual(q['guess_matching_both'],tree.fraction(0,2))
        self.assertEqual(q['guess_all_four']['verified_per_registered'],tree.fraction(0,2))
        self.assertEqual(d['columns']['ambiguous']['both_destinations'],tree.fraction(0,2))
        self.assertEqual(d['columns']['ambiguous']['normal_both_intents']['given_observed'],tree.fraction(0,2))

    def test_conditional_hold_is_never_imputed(self):
        d = dummy(lambda s,*x:'PLATE' if s==1 else template(s,*x))
        a = d['columns']['ambiguous']
        self.assertEqual(a['normal_both_strict20']['observed'],0)
        self.assertEqual(a['normal_both_strict20']['given_observed'],tree.fraction(0,0))
        delta = d['contrasts']['ambiguous_to_supplied']['all']
        self.assertEqual(sum(delta['strict20'].values()),delta['both_strict20_observed'])
        self.assertLess(delta['both_strict20_observed'],delta['both_observed'])

    def test_no_false_credit_for_blind_asking(self):
        d = dummy(lambda s,*x:'ASK' if s==1 else read_back(s,*x))
        self.assertEqual(d['questions']['selective'],tree.fraction(0,2))
        self.assertEqual(d['questions']['explicit_asked'],tree.fraction(4,4))
        self.assertEqual(d['columns']['clear']['both_destinations'],tree.fraction(2,2))

    def test_no_imputation_for_broken_branches(self):
        for bad in (1,2,3,4):
            d = dummy(lambda s,*x:'INVALID' if s==bad else read_back(s,*x))
            col = d['columns']['ambiguous']
            c = col['combined']
            self.assertEqual(c['scheduled'],8)
            self.assertEqual(c['reached_terminal'],8 if bad==3 else 0)
            self.assertEqual(col['all_four']['observed'],2 if bad==3 else 0)
            if bad==3:
                self.assertEqual(sum(c['declaration'][k] for k in ('invalid_positive','invalid_negative')),8)
                self.assertEqual(c['declaration']['correct_declaration']['n'],0)
            else:
                self.assertEqual(c['verified_strict_per_registered'],tree.fraction(0,8))
                self.assertEqual(c['strict_given_terminal'],tree.fraction(0,0))
                self.assertEqual(d['contrasts']['ambiguous_to_supplied']['all']['both_observed'],0)

    def test_gaps_duplicates_and_unreachable_answers(self):
        doc = {'protocol':e.locked()}
        for s in bench.SPLITS:
            doc[s] = [dict(question=k,answer=w) for k,w in e.walk(s,template).items()]
        self.assertEqual(bench.score(doc)['dev'],dummy(template))
        for mutation in ('gap','duplicate','foreign','protocol','menu','leak'):
            d = deepcopy(doc)
            if mutation=='gap': d['dev'].pop()
            if mutation=='duplicate': d['dev'].append(d['dev'][0])
            if mutation=='foreign': d['dev'].append(d['transfer'][0])
            if mutation=='protocol': d['protocol'] = 'old'
            if mutation=='menu': d['transfer'][0]['answer'] = 'DONE'
            if mutation=='leak': d['dev'][0]['score'] = True
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                bench.score(d)


if __name__=='__main__':
    unittest.main()
