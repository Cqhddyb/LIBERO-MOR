"""Public paired scorer and experiment ledger tests with only the existing first six trials."""
from copy import deepcopy
import unittest

import card174 as c


def repin(spec,data):
    pin = c.components.digest(spec)
    return spec,pin,dict(data,plan_sha256=pin)


class Receipts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pilot = c.read(c.HERE/'pilot.json')
        cls.status,cls.rows,data,_ = c.collect({-1:cls.pilot})
        spec = c.locked()[0]
        cls.second = repin(dict(spec,starts=spec['starts'][:1]),data)
        plan,historical = c.old.example()
        cls.first = plan,c.old.EXAMPLE,historical

    def test_inventory_has_no_partial_score(self):
        self.assertIsNone(self.status['scores'])
        self.assertFalse(self.status['complete'])
        self.assertEqual(self.status['pending'],list(range(6,534)))
        self.assertEqual(self.status['bindings'],{'-1':c.PILOT})
        for bad in ({},{-1:self.pilot,0:self.pilot},{-1:self.pilot,8:[]},{-1:self.pilot[::-1]}):
            with self.assertRaises(ValueError):
                c.collect(bad)

    def test_different_horizons_and_opportunities(self):
        for rows,budget,calls in [(list(self.rows.values())[:4],280,112),(list(self.rows.values())[4:],560,112)]:
            g = c.summarize(rows,budget)
            self.assertEqual(g['steps'],1120)
            self.assertEqual(g['policy_calls'],calls)
            self.assertNotIn('progress',g['events'])
            self.assertEqual(g['events']['strict20']['n'],g['events']['followed']['yes'])
            self.assertEqual(g['first_strict']['n'],g['events']['ever_strict']['yes'])
            with self.assertRaises(ValueError):
                c.summarize(rows,840-budget)

    def test_reject_changed_evidence(self):
        for field,value in [('exclusive_at_end',False),('ticket.profile',None),('result.replay','f'*64),
                            ('result.online.clock.full.sim_s',28),('result.online.clock.full.blocked_s',0),
                            ('result.online.query_ticks',[1]),('result.online.worker_ms_p50_p95',[1.0,0.1])]:
            doc = deepcopy(self.pilot[0]); row = doc
            for k in field.split('.')[:-1]:
                row = row[k]
            row[field.split('.')[-1]] = value
            with self.assertRaises(ValueError):
                c.p.check(0,doc)

    def test_compare_by_identity_not_input_order(self):
        spec,pin,data = self.second
        both = c.pairing.compare(self.first,self.second)
        swapped = spec,pin,dict(data,rows=data['rows'][::-1])
        self.assertEqual(both,c.pairing.compare(self.first,swapped))
        self.assertEqual(both['scores']['common']['sentences'],2)
        self.assertEqual(both['scores']['common']['starts'],1)
        self.assertEqual(both['scores']['layer_counts'][0][0],2)
        self.assertEqual(both['scores']['common']['paired']['strict']['joint_pass'],[[2,0],[0,0]])
        with self.assertRaises(ValueError):
            c.pairing.compare(self.first,self.first)
        with self.assertRaises(ValueError):
            c.pairing.compare(self.first,(spec,pin,dict(data,rows=data['rows']*2)))

    def test_changed_site_rejected_even_if_internally_consistent(self):
        for field in ('trace','handover'):
            spec,_,data = deepcopy(self.second)
            spec['starts'][0][field] = '1'*64
            for r in data['rows']:
                r['proof'][field] = '1'*64
            with self.assertRaisesRegex(ValueError,'different starts'):
                c.pairing.compare(self.first,repin(spec,data))

    def test_incomplete_no_scores(self):
        spec,pin,data = self.second
        p = c.pairing.compare(self.first,(spec,pin,dict(data,rows=data['rows'][:-1])))
        self.assertFalse(p['complete'])
        self.assertIsNone(p['scores'])
        self.assertEqual(list(map(len,p['missing'])),[0,1])

    def test_mixed_triples_excluded_not_negative(self):
        spec,_,data = deepcopy(self.second)
        replacements = {'ap':None,'bp':'4'*64}
        spec['starts'][0]['profiles'].update(replacements)
        for r in data['rows']:
            if r['result']['goal'] in replacements:
                r['proof']['profile'] = replacements[r['result']['goal']]
        result = c.pairing.compare(self.first,repin(spec,data))['scores']
        self.assertEqual(result['layer_counts'][0],[0,1,1])
        self.assertEqual(result['common']['sentences'],0)
        self.assertIsNone(result['common']['first']['strata']['strict'][0]['joint_pass']['rate'])

    def test_pair_direction_and_local_not_strict(self):
        x = c.pairing.compare(self.first,self.second)['scores']['common']
        self.assertEqual(x['paired']['strict']['independent_pass_count'][0][0],2)
        a = c.components.score(*self.first)['scores']['sentences'][0]
        b = deepcopy(a)
        b['singles']['local'] = [True,True]
        paired = c.pairing.distribution([(a,b)])['paired']
        self.assertEqual(paired['local']['both_independent_pass'],[[0,1],[0,0]])
        self.assertEqual(paired['strict']['both_independent_pass'],[[1,0],[0,0]])
