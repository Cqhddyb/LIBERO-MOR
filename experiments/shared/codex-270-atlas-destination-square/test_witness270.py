"""Synthetic, non-dispatching negative controls for each additional cell."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import run270 as r


def example(i=0):
    j = r.job(i)
    a,b,tray,basket,cup = names = list(map(r.bank.inst,r.square.SCENES[j['scene']].objects))
    bystanders = [cup, basket if i%2==0 else tray]
    atoms = {k:'0'*530+('3' if k in j['goal'].split('-') else '0')*30 for k in r.judge.ATOMS}
    fingers = {k:'0'*560 for k in names}
    fingers[a] = '0'*80+'3'*140+'0'*340
    fingers[b] = '0'*360+'3'*140+'0'*60
    bodies = {k:dict(max_mm=0.,max_deg=0.,contact_ticks=0,within_limits=True) for k in bystanders}
    streams = dict(atoms=atoms,fingers=fingers,robot={k:'0'*560 for k in bystanders},
                   collateral=dict(minimal_effect=True,contact_ticks=0,by_body=bodies))
    return dict(reset=j['reset'],events=[[83,111,155],[83,111,155]],commands='1'*64,states='2'*64,
                release_mm=[[0,0],[120,0] if i%2==0 else [56,56]],sim_us=28000000,streams=streams)


def count(d,i=0):
    return r.inspect(i,dict(ticket=r.ticket(i),physical=d,replay=r.sha(r.encode(d))))


class Witness(unittest.TestCase):
    def test_pair(self):
        for i in range(8):
            f = count(example(i),i)
            self.assertTrue(f['witnessed'] and f['strict20'] and f['tolerant'])
            self.assertEqual(f['first_strict'],540)

    def test_streak_end(self):
        d = example()
        d['streams']['atoms']['ap'] = '0'*531+'3'*29
        self.assertIsNone(count(d)['strict20'])
        d['streams']['atoms']['ap'] = '0'*530+'3'*29+'0'
        f = count(d)
        self.assertTrue(f['lost'])
        self.assertFalse(f['strict20'] or f['strict'])

    def test_unused_is_bystander(self):
        d = example()
        s = d['streams']
        s['fingers']['basket_1'] = '1'*3+'0'*557
        with self.assertRaises(ValueError):
            count(d)
        s['robot']['basket_1'] = s['fingers']['basket_1']
        c = s['collateral']
        c['by_body']['basket_1']['contact_ticks'] = 3
        c.update(contact_ticks=3,minimal_effect=False)
        f = count(d)
        self.assertTrue(f['other_run3'] and f['strict'])
        self.assertFalse(f['tolerant'])

    def test_union_not_sum(self):
        d = example(1)
        s = d['streams']
        for k in s['robot']:
            s['robot'][k] = '11'+'0'*558
            s['collateral']['by_body'][k]['contact_ticks'] = 2
        s['collateral']['contact_ticks'] = 2
        self.assertTrue(count(d,1)['tolerant'])
        s['collateral'].update(contact_ticks=4,minimal_effect=False)
        with self.assertRaises(ValueError):
            count(d,1)

    def test_no_contact_does_not_imply_no_effect(self):
        d = example(1)
        c = d['streams']['collateral']
        c['by_body']['wooden_tray_1'].update(max_mm=12.,within_limits=False)
        c['minimal_effect'] = False
        f = count(d,1)
        self.assertTrue(f['strict'])
        self.assertFalse(f['other_run3'] or f['tolerant'])

    def test_contact_or_carry_missing(self):
        d = example()
        d['streams']['atoms']['bp'] = '1'*560
        self.assertFalse(count(d)['witnessed'])
        d = example()
        d['streams']['atoms']['br'] = '1'*560
        self.assertFalse(count(d)['witnessed'])
        d = example()
        d['events'][0][2] = None
        self.assertFalse(count(d)['witnessed'])

    def test_reject_wrong_reset_span_and_partial_events(self):
        for k,v in [('release_mm',[[10,0],[-10,0]]),('events',[[83,None,180],[83,112,144]]),
                    ('sim_us',True),('reset',r.job(2)['reset'])]:
            with self.assertRaises(ValueError):
                count(dict(example(),**{k:v}))
        with self.assertRaises(ValueError):
            count(example(),1)
        for bad in (True,-1,350):
            with self.assertRaises(ValueError):
                r.job(bad)

    def test_basket_and_rotated_tray(self):
        np = r.np
        down = np.array([-.2,-.2])
        for box,axes,half,distance in [('basket',np.eye(3),[1,1,1],.056*np.sqrt(2)),
                                      ('wooden_tray',np.eye(3)[[2,0,1]],[.1,.1,.15],.12)]:
            a,b = r.destinations(box,np.zeros(2),axes,half,down)
            self.assertAlmostEqual(float(np.linalg.norm(a-b)),distance)
            self.assertLess(np.linalg.norm(a-down),np.linalg.norm(b-down))
