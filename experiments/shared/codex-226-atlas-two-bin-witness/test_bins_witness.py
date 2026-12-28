from copy import deepcopy
import unittest

import run226 as r
from run226 import judge,plan,bank


def example(i=0):
    j = r.job(i)
    a,b,tray,basket,spare = map(bank.inst,r.gate.scene(j['slot']).objects)
    atoms = {k:('0'*530+'3'*30 if k in j['goal'].split('-') else '0'*560) for k in judge.ATOMS}
    mask = '0'*80+'3'*140+'0'*60
    fingers = {a:mask+'0'*280,b:'0'*280+mask,tray:'0'*560,basket:'0'*560,spare:'0'*560}
    body = dict(max_mm=0.,max_deg=0.,within_limits=True,contact_ticks=0)
    collateral = dict(by_body={spare:body},contact_ticks=0,minimal_effect=True)
    streams = dict(atoms=atoms,fingers=fingers,collateral=collateral)
    data = dict(commands='a'*64,states='b'*64,streams=streams,events=[[83,112,151],[83,120,151]],sim_us=28000000)
    return dict(ticket=r.ticket(i),physical=data,replay=r.sha(r.encode(data)))


class Sorting(unittest.TestCase):
    def test_schedule(self):
        jobs,pin = plan.locked()
        self.assertEqual(pin,r.PLAN)
        self.assertEqual([j['slot'] for j in jobs[:4]],[0,0,1,1])
        self.assertEqual(len({v['request'] for v in jobs}),120)
        self.assertEqual(len({v['semantic'] for v in jobs}),90)
        for a,b in zip(jobs[::2],jobs[1::2],strict=True):
            self.assertEqual((a['goal'],b['goal']),('ap-br','ar-bp'))
            self.assertEqual(a['admission'],b['admission'])
            self.assertNotEqual(a['bddl'],b['bddl'])
            self.assertNotIn('plate',r.gate.scene(a['slot']).objects)
        for i in (False,-1,120):
            self.assertRaises(ValueError,r.job,i)

    def test_reversal_is_not_a_solution(self):
        x = example()
        self.assertTrue(r.inspect(0,x)['witnessed'])
        self.assertRaises(ValueError,r.inspect,1,x)
        x['ticket'] = r.ticket(1)
        outcome = r.inspect(1,x)
        self.assertTrue(outcome['reversed_predicate'])
        self.assertFalse(outcome['strict'] or outcome['witnessed'])

    def test_native_is_not_a_supported_placement(self):
        for key in ('ap','br'):
            d = example()['physical']
            d['streams']['atoms'][key] = '0'*550+'1'*10
            z = judge.witness(r.job(0)['scene'],'ap-br',d['streams'],d['events'])
            self.assertTrue(z['strict'] and z['tolerant'])
            self.assertIsNone(z['strict20'])
            self.assertFalse(z['supported'] or z['witnessed'])
        d = example()['physical']
        d['streams']['atoms']['bp'] = '0'*559+'1'
        z = judge.witness(r.job(0)['scene'],'ap-br',d['streams'],d['events'])
        self.assertTrue(z['strict'] and z['reversed_predicate'])
        self.assertFalse(z['witnessed'])

    def test_spare_and_receivers_are_distinct(self):
        j = r.job(0)
        d = example()['physical']
        s = d['streams']
        body = s['collateral']['by_body'][bank.inst(bank.BYSTANDER)]
        body.update(max_mm=11.,within_limits=False)
        s['collateral']['minimal_effect'] = False
        flags = judge.score(j['scene'],j['goal'],s)
        self.assertTrue(flags['strict'])
        self.assertFalse(flags['tolerant'])
        s['collateral']['by_body']['wooden_tray_1'] = body
        self.assertRaises(ValueError,judge.score,j['scene'],j['goal'],s)

    def test_incomplete_grasp_or_missing_body(self):
        j = r.job(1)
        d = example(1)['physical']
        for v in ([82,112,151],[83,150,111],[83,None,165],[83,112,250]):
            self.assertRaises(ValueError,judge.witness,j['scene'],j['goal'],d['streams'],[v,d['events'][1]])
        d['events'][0][-1] = None
        self.assertFalse(judge.witness(j['scene'],j['goal'],d['streams'],d['events'])['witnessed'])
        del d['streams']['fingers']['basket_1']
        self.assertRaises(ValueError,judge.score,j['scene'],j['goal'],d['streams'])

    def test_tamper(self):
        row = example()
        row['physical']['events'][1][2] = 177
        self.assertRaises(ValueError,r.inspect,0,row)
        bad = deepcopy(row)
        bad['physical']['sim_us'] = 28000001
        bad['replay'] = r.sha(r.encode(bad['physical']))
        self.assertRaises(ValueError,r.inspect,0,bad)
