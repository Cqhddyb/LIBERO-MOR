from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[3]/'scripts'))
import vla_diag_rua_process as c
from vla_diag_rua_process import p, menus, joint, SINGLE
import example167


def synthetic():
    def ask(_,text,rgb):
        return example167.decide(text,None,None)
    original=joint.panel(ask)[0]
    def answers(menu):
        d=menus.control('abstain',menu)
        d['answers']={k:ask(k,t,None) for k,t in menu.panel.frozen()[1].items()}
        return d
    return original,answers(menus.exam.mixed),answers(SINGLE)


class Process(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.docs=synthetic()
        cls.report=c.score(*cls.docs)

    def test_three_rosters(self):
        size=c.preflight()
        self.assertEqual(size[1:],(160,160))
        self.assertEqual(self.report['unique_packets'],self.report['original']['accounting']['distinct']+320)
        self.assertEqual(self.report['new_physical_trials'],0)

    def test_not_positional(self):
        self.assertEqual([a['group'] for a in self.report['pairs'][:4]],[0,1,3,2])
        bank=p.e.bank()
        rows,_=bank.play(lambda k,t,r:self.docs[0]['answers'][k])
        with self.assertRaises(ValueError):
            c.bind(bank,2,rows[4],rows[5],'matched')
        with self.assertRaises(ValueError):
            c.routing(rows[0],rows[3])
        bad=deepcopy(rows[1]);bad['pre_release']['target_mask']=0
        with self.assertRaises(ValueError):
            c.bind(bank,0,rows[0],bad,'matched')

    def test_declarations_not_inherited(self):
        before=self.report['original']['routed']['transfer']['combined']
        self.assertEqual(before['declaration']['done']['n'],0)
        self.assertGreater(before['strict_given_terminal']['n'],0)
        for k in c.PANELS:
            for m in p.MODES:
                r=self.report['transfer']['interfaces'][k][m]
                self.assertEqual(r['route_and_all_four']['n'],16)
                self.assertNotIn('declaration',r)

    def test_abstain(self):
        doc=joint.panel(lambda *_:'INVALID')[0]
        z=c.score(doc,*self.docs[1:])['transfer']
        self.assertEqual(z['route']['invalid'],16)
        for k in c.PANELS:
            r=z['interfaces'][k]['name']
            self.assertIsNone(r['route_matched']['both_orders']['rate'])
            self.assertEqual(r['route_and_all_four']['n'],0)
            self.assertEqual(r['supplied']['both_orders']['n'],16)

    def test_wrong_route_excluded(self):
        def answer(k,text,rgb):
            if 'Which package should' in text:
                return 'PUDDING'
            if 'Where should' in text:
                return 'PLATE'
            return 'INVALID'
        z=c.score(joint.panel(answer)[0],*self.docs[1:])['transfer']
        self.assertEqual(z['route'],dict(invalid=0,wrong_package=8,wrong_destination=4,matched=4))
        self.assertEqual(z['appropriate'],c.tree.fraction(0,4))
        self.assertEqual(z['interfaces']['single']['button']['route_and_all_four'],c.tree.fraction(4,16))

    def test_disjoint_outcomes(self):
        r=SINGLE.panel.frozen()[0]['rows'][0]
        keys=[r['refs'][i]['direct']['name'] for i in p.INTENTS]
        for pair,kind in [(('RETRY','RETRY'),'same_direct'),(('RETRACT','RETRACT'),'same_delegate'),
                          (('RETRACT','RETRY'),'reversed'),(('RETRY','INVALID'),'invalid'),
                          (('RETRY','RETRACT'),'both')]:
            self.assertEqual(c.classify(r,'name','direct',dict(zip(keys,pair))),kind)

    def test_unbound_or_missing_answer(self):
        with self.assertRaises(ValueError):
            c.score(self.docs[0],self.docs[2],self.docs[1])
        for i in range(3):
            bad=deepcopy(self.docs);bad[i]['answers'].popitem()
            with self.assertRaises(ValueError):
                c.score(*bad)
