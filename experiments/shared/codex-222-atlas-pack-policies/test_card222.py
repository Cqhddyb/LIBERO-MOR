from copy import deepcopy
import unittest

import card222 as c
from card222 import r,p


class Card(unittest.TestCase):
    def test_incomplete_no_estimate(self):
        panel = p.locked()[0]
        for name in p.POLICIES:
            d,records = c.collect(name,{})
            self.assertEqual(records,{})
            self.assertEqual(d['pending'],[r['index'] for r in panel['jobs']])
            self.assertIsNone(d['scores'])
            self.assertRaises(ValueError,c.collect,name,{-1:[]})
            self.assertRaises(ValueError,c.collect,name,{0:[]})
            self.assertRaises(ValueError,c.collect,name,{True:[]})

    def test_tbd_pilot_is_part_of_the_panel(self):
        early = c.read(c.HERE/'tbd-pilot.json')
        card,items = c.collect('tbd',{-1:early})
        self.assertEqual(list(items),[0,17])
        self.assertEqual(len(card['pending']),72)
        self.assertIsNone(card['scores'])
        self.assertEqual(sum(x['clock']['full']['complete_calls'] for x in items.values()),94)
        self.assertTrue(items[0]['flags']['regrasp'])
        self.assertIsNone(items[17]['flags']['terminal']['touch_first'])
        self.assertRaises(ValueError,c.collect,'tbd',{-1:early[::-1]})
        self.assertRaises(ValueError,c.collect,'molmo',{-1:early})

    def test_molmo_first_placement_survives_without_joint_success(self):
        early = c.read(c.HERE/'molmo-pilot.json')
        card,items = c.collect('molmo',{-1:early})
        self.assertEqual(list(items),[0,17])
        self.assertEqual(len(card['pending']),72)
        self.assertIsNone(card['scores'])
        self.assertEqual(sum(x['clock']['full']['complete_calls'] for x in items.values()),112)
        first = items[0]['flags']
        self.assertFalse(first['terminal']['strict'] or first['tolerant'])
        self.assertEqual(first['leader'],'ar')
        self.assertEqual(first['placed']['ar']['first'],242)
        self.assertTrue(first['placed']['ar']['end'])
        self.assertEqual(first['placed']['ar']['after']['observed'],318)
        self.assertEqual(first['placed']['ar']['after']['gap_ticks'],0)
        self.assertIsNone(items[17]['flags']['leader'])
        self.assertRaises(ValueError,c.collect,'tbd',{-1:early})
        self.assertRaises(ValueError,c.collect,'molmo',{-1:early[::-1]})

    def test_no_order_or_opportunity_inflation(self):
        def fixture(leader,first,end,gap):
            observed = 560-first
            event = dict(end=end,after=dict(observed=observed,gap_ticks=gap,predicate=gap>0,
                direct_contact=False,finger=False,only_contact=False))
            return dict(leader=leader,placed={'ar':event,'br':event})
        flags = [fixture('br',200,True,1),fixture('ar',350,False,4),fixture('br',560,True,0),
                 fixture('tie',170,True,0),fixture(None,0,False,0)]
        self.assertEqual(c.retention(flags),dict(n=5,ar=1,br=2,none=1,tie=1,eligible=2,no_followup=1,
                retained=1,lost=1,any_gap=2,gap_then_retained=1,gap_ticks=5,predicate=2,direct_contact=0,
                finger=0,only_contact=0))

    def test_historical_controls_do_not_fill_missing_starts(self):
        a,b = (c.reference(name) for name in p.POLICIES)
        self.assertNotEqual(a[1],b[1])
        self.assertEqual(a[0].keys(),b[0].keys())
        self.assertEqual(len(a[0]),32)
        self.assertIn(0,a[0])
        self.assertNotIn(17,a[0])
        self.assertRaises(ValueError,c.components,{},a[0])

    def test_synthetic_clock_and_retention_totals(self):
        # Existing privileged event streams and artificial times, never submitted as policy results.
        data = p.source.evidence()
        records = {}
        for j in p.locked()[0]['jobs']:
            i = j['index']
            stream = data[i]['physical']['streams']
            flags = r.scoring.score(j['proof']['scene'],stream,[83,363])
            flags['terminal']['strict_first'] = 310
            stamp = dict(ticks=560,complete_calls=56,wall_s=42.,sim_s=28.,blocked_s=18.,wall_minus_sim_s=14.)
            records[i] = dict(semantic=j['semantic'],flags=flags,hardware='a' if i==0 else 'b',cell='test',
                              clock=dict(full=stamp,first_strict=dict(stamp,ticks=310,complete_calls=31)))
        z = c.scores('molmo',records)
        self.assertEqual((z['all']['n'],z['all']['semantics'],z['all']['strict_semantics']),(74,58,58))
        self.assertEqual(z['all']['targets_at_end'],[0,0,74])
        self.assertEqual((z['overlap']['n'],z['additional']['n']),(32,42))
        self.assertEqual(sum(v['n'] for v in z['components'].values()),32)
        self.assertEqual(z['clocks_by_device_class']['a']['full']['totals']['calls'],56)
        self.assertEqual(z['clocks_by_device_class']['b']['first_strict']['n'],73)
        self.assertEqual(c.timing([]),dict(n=0,totals=None))
        no_time = deepcopy(records[0]['flags'])
        no_time['terminal'].update(strict_first=None,strict=False,followed=False,strict20=None)
        x = c.summary([dict(flags=no_time,semantic='s')])
        self.assertEqual((x['strict20'],x['followed'],x['ever_strict']),(0,0,0))
