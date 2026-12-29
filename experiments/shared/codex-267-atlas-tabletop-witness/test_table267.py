"""Synthetic logged event controls only. No policies, simulation or image reads."""
from collections import Counter
from copy import deepcopy
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import run267 as r


def sample(i):
    j = r.job(i)
    scene = r.cpu.scene(j['slot'])
    a,b,tray,basket,spare = map(r.bank.inst,scene.objects)
    atoms = {k:'0'*530+('3' if k in j['goal'].split('-') else '0')*30 for k in r.judge.ATOMS}
    masks = '0'*80+'3'*140+'0'*60
    fingers = {a:masks+'0'*280,b:'0'*280+masks,tray:'0'*560,basket:'0'*560,spare:'0'*560}
    body = dict(within_limits=True,contact_ticks=0,max_mm=0.,max_deg=0.)
    other = dict(contact_ticks=0,minimal_effect=True,by_body={spare:body})
    streams = dict(fingers=fingers,atoms=atoms,collateral=other)
    data = dict(events=[[83,110,150],[83,113,155]],streams=streams,commands='1'*64,states='0'*64,sim_us=28000000)
    return dict(ticket=r.ticket(i),physical=data,replay=r.sha(r.encode(data)))


class TableControls(unittest.TestCase):
    def test_scope(self):
        jobs,pin = r.plan.locked()
        self.assertEqual(r.PLAN,pin)
        self.assertEqual(Counter(r.cpu.scene(j['slot']).arena for j in jobs),dict(main=90,kitchen=90,living=80,study=90))
        self.assertEqual([j['slot'] for j in jobs[::2]],r.source.physical()['passed'])
        self.assertEqual({r.cpu.scene(j['slot']).arena for j in jobs[:8]},set(r.p.SURFACES))
        for a,b in zip(jobs[::2],jobs[1::2],strict=True):
            for field in ('slot','scene','start','reset','trace','end','seed'):
                self.assertEqual(a[field],b[field])
            self.assertNotEqual(a['semantic'],b['semantic'])
            self.assertEqual((a['goal'],b['goal']),r.p.GOALS)
        for i in (True,-1,350):
            with self.assertRaises(ValueError):
                r.job(i)

    def test_body_vocabulary_not_a_world(self):
        for i in range(8):
            row = sample(i)
            j = r.job(i)
            s = r.cpu.scene(j['slot'])
            self.assertTrue(r.inspect(i,row)['witnessed'])
            for name in r.judge.bins.TABLES:
                table = r.judge.bins.SortingScene(name,s.a,s.b)
                self.assertNotEqual(table.id,j['scene'])
                self.assertNotEqual(table.start(0)['seed'],j['seed'])
                with self.assertRaises(ValueError):
                    r.plan.vocabulary(table)
                payload = row['physical']
                self.assertEqual(r.judge.witness(table.id,j['goal'],payload['streams'],payload['events']),r.inspect(i,row))

    def test_reversal_or_wrong_clock(self):
        row = sample(0)
        with self.assertRaises(ValueError):
            r.inspect(1,row)
        row['ticket'] = r.ticket(1)
        self.assertTrue(r.inspect(1,row)['reversed_predicate'])
        self.assertFalse(r.inspect(1,row)['witnessed'])
        row['physical']['sim_us'] -= 1
        row['replay'] = r.sha(r.encode(row['physical']))
        with self.assertRaises(ValueError):
            r.inspect(1,row)

    def test_failed_control_is_valid_data(self):
        for kind in ('lack_support','reversed','finger','missed_carry'):
            row = sample(2)
            d = row['physical']
            if kind=='lack_support':
                d['streams']['atoms']['ap'] = '1'*560
            elif kind=='reversed':
                d['streams']['atoms']['bp'] = '0'*559+'1'
            elif kind=='finger':
                d['streams']['fingers']['basket_1'] = '0'*559+'1'
            else:
                d['events'][0][2] = None
            row['replay'] = r.sha(r.encode(d))
            self.assertFalse(r.inspect(2,row)['witnessed'])

    def test_wrong_state_ends_before_commands(self):
        from types import SimpleNamespace
        j = r.job(0)
        scene = r.cpu.scene(j['slot'])
        path = SimpleNamespace(read_bytes=lambda:scene.compile(0,j['goal'])[1].encode())
        snapshot = deepcopy(r.source.physical()['rows'][j['slot']]['branches'][0])
        snapshot['state']['trace'] = 'e'*64
        seen = []
        env = SimpleNamespace(close=lambda:seen.append(True))
        with (patch.object(r.cpu.g.admission,'task_file',return_value=(path,j['seed'])),
              patch.object(r.cpu.g,'engine',return_value=env),patch.object(r.cpu,'observe',return_value=snapshot)):
            with self.assertRaises(ValueError):
                r.handover(j,None,False)
        self.assertEqual(seen,[True])

    def test_tamper(self):
        for field in ('commands','states','events'):
            row = sample(5)
            row['physical'][field] = None
            with self.assertRaises(ValueError):
                r.inspect(5,row)


if __name__=='__main__':
    unittest.main()
