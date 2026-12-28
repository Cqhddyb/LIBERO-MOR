from copy import deepcopy
from itertools import product
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[3]/'scripts'))
from vla_diag_rua_crossed import score


def result(value):
    return dict(strict=value,tolerant=value,other_run3=not value)


def choice(direct,delegate,selected):
    return dict(direct=result(direct),delegate=result(delegate),selected=selected,
                observed=result(direct if selected=='direct' else delegate))


def doc(x='delegate',y='direct'):
    pair = dict(key='pair-a',eligible=True,normal=choice(True,True,x),interrupted=choice(True,False,y))
    return dict(registered=['pair-a'],pairs=[pair])


class Routing(unittest.TestCase):
    def test_move_word_not_outcome(self):
        report = score(doc())['scheduled']
        self.assertEqual(report['normal']['strict']['both'],1)
        self.assertEqual(report['interrupted']['strict']['loss'],1)
        self.assertEqual(report['all']['strict']['crossed'],1)
        self.assertEqual(report['all']['other_run3']['gain'],1)
        self.assertEqual(report['both_strict']['loss'],1)
        self.assertEqual(report['all']['direct']['bound'],report['all']['direct']['crossed'])

    def test_identical_words_do_not_flip(self):
        for word in ('direct','delegate'):
            panel = score(doc(word,word))['scheduled']
            self.assertEqual(panel['changed_pairs'],0)
            self.assertEqual(panel['all']['strict']['gain']+panel['all']['strict']['loss'],0)

    def test_exhaustive_binary_table(self):
        for a,b,c,d,x,y in product((False,True),repeat=6):
            words = ('delegate','direct')
            packet = doc()
            packet['pairs'][0].update(normal=choice(a,b,words[x]),interrupted=choice(c,d,words[y]))
            expected = ((b,a)[y],(d,c)[x])
            out = score(packet)['scheduled']
            self.assertEqual(out['normal']['strict']['crossed'],int(expected[0]))
            self.assertEqual(out['interrupted']['strict']['crossed'],int(expected[1]))
            self.assertEqual(out['both_strict']['crossed'],int(all(expected)))
            self.assertEqual(out['all']['direct']['crossed'],x+y)

    def test_absent_opportunity_not_a_failure(self):
        x = doc()
        x['pairs'][0]['eligible'] = False
        out = score(x)
        self.assertEqual(out['scheduled']['pairs'],1)
        self.assertEqual(out['opportunities']['all']['strict']['pairs'],0)

    def test_incomplete_or_invalid(self):
        x = doc()
        x['pairs'][0]['interrupted']['selected']='invalid'
        self.assertRaises(ValueError,score,x)
        x = doc()
        x['pairs'][0]['normal']['observed']['strict']=False
        self.assertRaises(ValueError,score,x)
        x = doc()
        x['pairs'][0]['interrupted']['delegate']['strict']=None
        self.assertRaises(ValueError,score,x)
        x = doc()
        x['registered'].append('pair-b')
        self.assertRaises(ValueError,score,x)
        x['pairs'].insert(0,dict(deepcopy(x['pairs'][0]),key='pair-b'))
        self.assertRaises(ValueError,score,x)
