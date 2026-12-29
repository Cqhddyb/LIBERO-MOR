"""Synthetic branch choices and sealed pilot events, no live simulator or model calls."""
from copy import deepcopy
import unittest

import audit285 as e
import recount285 as counter
from audit285 import physical as p

SCENE = next(iter(p.swap.SCENES))


def history(goal,begin=525,end=560):
    return dict(atoms={k:'0'*begin+('3' if k in goal.split('-') else '0')*(end-begin)+'0'*(560-end)
                       for k in p.ATOMS},fingers={x+'_1':'0'*560 for x in p.swap.SCENES[SCENE].objects})


def sample():
    refs,bank = [],{}
    for g in p.GOALS:
        keys = [e.pin([g,i]) for i in (0,1)]
        refs.append(dict(semantic=e.pin(g),slot=22,room='main',scene=SCENE,goal=g,order=[1,-1],keys=keys,
                         rgb=[[e.pin([i,k]) for k in (1,2)] for i in (0,1)],instruction=f'put the objects in {g}'))
        s = history(g)
        for i,d in enumerate((1,-1)):
            bank[22,i,p.swap.route(g,d)] = dict(scene=SCENE,goal=g,streams=s,camera=keys[i],own=p.rescore(SCENE,g,s))
    return refs,bank


class Joint(unittest.TestCase):
    def test_receipts(self):
        refs,bank = e.evidence(True)
        self.assertEqual(len(counter.oracle(refs,bank)),32)
        self.assertEqual(e.census(refs,bank)['exchanged']['strict'],13)
        lost = deepcopy(bank)
        lost[0,1,'BT']['camera'] = lost[0,0,'BT']['camera']
        with self.assertRaises(ValueError):
            p.matrix(refs,lost)

    def test_goal_first(self):
        s = history('ap-br')
        self.assertTrue(p.rescore(SCENE,'ap-br',s)['strict'])
        self.assertFalse(p.rescore(SCENE,'ar-bp',s)['strict'])
        s['fingers']['basket_1'] = '333'+'0'*557
        self.assertFalse(p.rescore(SCENE,'ap-br',s)['other_run3'])
        self.assertTrue(p.rescore(SCENE,'ap-bp',s)['other_run3'])
        s['fingers']['basket_1'] = '0'*559+'2'
        self.assertFalse(p.rescore(SCENE,'ap-br',s)['strict'])
        s['atoms']['br'] = '3'*559
        self.assertRaises(ValueError,p.rescore,SCENE,'ap-br',s)

    def test_windows(self):
        g = 'ap-bp'
        for start,end,strict,first,kept,lost in [(530,560,True,540,True,False),
                 (531,560,True,541,None,False),(470,499,False,480,False,True),
                 (10,40,False,20,True,True),(551,560,False,None,None,None)]:
            m = p.rescore(SCENE,g,history(g,start,end))
            self.assertEqual(tuple(m[k] for k in ('strict','first_strict','strict20','lost')),
                             (strict,first,kept,lost))

    def test_wrong_but_passed(self):
        refs,bank = sample()
        a = p.matrix(refs,bank)[22,'ap-br',0]
        self.assertTrue(p.attribution(a,'TB','BT')['switch_rescue'])
        self.assertEqual(p.attribution(a,'TB','INVALID')['case'],'invalid')
        a['TB'],a['BT'] = a['BT'],a['TB']
        r = p.attribution(a,'TB','BT')
        self.assertEqual((r['case'],r['loss_if_correct']),('wrong_success',True))
        r2 = p.attribution(a,'TB','TB')
        self.assertTrue(r2['other_only'])
        self.assertEqual(p.aggregate([r,r2])['any_tool_strict'],2)

    def test_references_not_executions(self):
        refs,bank = sample()
        table = p.matrix(refs,bank)
        prompts,keys = p.visual.design(refs)
        answers = dict.fromkeys(prompts,'INVALID')
        for (slot,g,menu,view,i),q in keys.items():
            if view=='real':
                tool = p.swap.route(g,(1,-1)[i])
                answers[q] = 'ABCD'[p.visual.ALIASES[menu].index(tool)]
        report = e.compare(refs,answers,table)
        self.assertEqual((report['distinct_physical_branches'],report['model_queries'],report['references']),(8,24,32))
        for v in report['menus'].values():
            self.assertEqual(v['real']['all_eight'],1)
            self.assertEqual(v['real']['total']['strict'],8)
            self.assertEqual(v['gray']['total']['invalid'],8)
            self.assertEqual(v['gray']['total']['invalid_rescue'],8)
            self.assertEqual(v['gray']['total']['executed'],0)
        answers.popitem()
        self.assertRaises(ValueError,p.score,refs,answers,table)


if __name__=='__main__':
    unittest.main()
