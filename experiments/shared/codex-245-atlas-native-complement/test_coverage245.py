"""Independent synthetic evidence only. Do not open policy receipts or the running queue."""
import gzip
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parent))
import coverage245 as c
import independent245 as independent
import summary245 as summary


def fake(doc,name,i):
    ref = doc['rows'][i]
    bodies = independent.bodies(ref)
    zero = '0'*560
    bystander = dict(contact_ticks=0,within_limits=True,max_mm=0,max_deg=0)
    streams = dict(fingers={k:zero for k in bodies},atoms={k:zero for k in ('ap','ar','bp','br')},
                   collateral=dict(by_body={bodies[-1]:bystander},minimal_effect=True,contact_ticks=0))
    ticket = dict(index=i,key=ref['keys'][name],policy=name,profile=doc['profiles'][name]['profile'],
                  roster=independent.PLAN,proof=c.pin(ref),request=ref['request'])
    code = c.pin(['synthetic',name,i])
    physical = dict(streams=streams,commands=code,states=code,end=code,close_segments=[])
    h = c.BLOCKS[name]
    calls = list(range(1,561,h))
    full = dict(ticks=560,sim_s=28.,wall_s=56.,wall_minus_sim_s=28.,sim_per_wall=0.5,
                blocked_s=10.,request_union_s=10.,request_sum_s=10.,complete_calls=len(calls),inflight_calls=0,
                nonblocking_inflight_s=0,p50_ms=100.,p95_ms=200.)
    online = dict(query_ticks=calls,worker_ms_p50_p95=[80.,160.],clock=dict(full=full,first_strict=None))
    return dict(ticket=ticket,hardware=independent.DEVICE,exclusive_at_end=True,physical=physical,
                online=online,replay=c.pin(physical),inputs=[c.pin(['synthetic',i])]*len(calls),
                chunks=dict(native=code,submitted=code,used=[min(561-t,h) for t in calls]))


class Prefix(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.doc = c.roster()
        self.pilot = self.add(-1)
        fixed = patch.object(c,'PILOT',self.pilot)
        fixed.start()
        self.addCleanup(fixed.stop)

    def add(self,s,fault=None):
        rows = {k:[fake(self.doc,k,i) for i in c.indices(s)] for k in c.BLOCKS}
        if fault=='time':
            rows['tbd'][0]['online']['clock']['full']['sim_s'] = 10.
        elif fault=='order':
            rows['molmo'].reverse()
        elif fault=='short':
            rows['molmo'].pop()
        if s<0:
            (self.root/'native-pilot.json').write_text(json.dumps(rows),encoding='utf8')
        else:
            for k,v in rows.items():
                (self.root/f'{k}-shard{s}.json.gz').write_bytes(gzip.compress(json.dumps(v).encode()))
        return c.pin(rows)

    def test_incremental_or_full_chain(self):
        self.assertEqual(c.coverage(self.root,self.pilot)['missing_policy_receipts'],372)
        h = self.add(0)
        doc = c.coverage(self.root,self.pilot,h)
        self.assertEqual(doc['paired_requests'],16)
        self.assertEqual(doc['paired_starts'],8)
        self.assertEqual(doc['calls'],{'molmo':896,'tbd':752})
        self.assertIsNone(doc['score'])
        self.assertEqual(c.coverage(self.root,c.extend(self.pilot,0,h)),doc)
        self.assertRaises(ValueError,c.coverage,self.root,self.pilot)
        self.assertRaises(ValueError,c.coverage,self.root,'b'*64,h)
        self.assertRaises(ValueError,c.coverage,self.root,self.pilot,'a'*64)

    def test_incomplete_or_skipped(self):
        h = self.add(1)
        self.assertRaisesRegex(ValueError,'gap',c.coverage,self.root,self.pilot,h)
        (self.root/'molmo-shard1.json.gz').rename(self.root/'molmo-shard0.json.gz')
        self.assertRaisesRegex(ValueError,'incomplete',c.coverage,self.root,self.pilot,h)
        (self.root/'unexpected.json.gz').touch()
        self.assertRaisesRegex(ValueError,'unknown',c.coverage,self.root,self.pilot,h)

    def test_one_side(self):
        (self.root/'molmo-shard0.json.gz').touch()
        self.assertRaisesRegex(ValueError,'incomplete',c.coverage,self.root,self.pilot)

    def test_structure_precedes_digest(self):
        for fault in ('short','order','time'):
            with self.subTest(fault=fault):
                self.assertRaises(ValueError,c.coverage,self.root,self.pilot,self.add(0,fault))

    def test_full_no_scores(self):
        chain = self.pilot
        for s in range(16):
            chain = c.extend(chain,s,self.add(s))
        doc = c.coverage(self.root,chain)
        self.assertEqual(doc,dict(chain=chain,includes_pilot=True,paired_shards=16,paired_requests=190,
                                   paired_starts=95,distinct_goals=164,missing_policy_receipts=0,
                                   calls={'molmo':10640,'tbd':8930},score=None))


class Denominators(unittest.TestCase):
    def setUp(self):
        self.roster = c.roster()['rows']
        def data(i,ref,name):
            first = (540,541,10,None)[i%4]
            event = dict(strict=i%4 in (0,1),tolerant=i%4 in (0,2),first_strict=first,
                         followed=i%4 in (0,2),strict20=(True,None,False,None)[i%4],
                         lost=(False,False,True,None)[i%4],other_run3=False,
                         local=dict(first=[10,None],last=[False,False]))
            return dict(request=ref['request'],key=ref['keys'][name],event=event,
                        clock=dict(wall_s=50.,sim_s=28.,wall_minus_sim_s=22.,blocked_s=11.))
        self.rows = {k:{i:data(i,ref,k) for i,ref in enumerate(self.roster)} for k in c.BLOCKS}

    def test_cross_and_nested_clocks(self):
        result = summary.complete(self.roster,self.rows)['molmo']
        x = result['all']
        self.assertEqual(x['strict_by_tolerant'],dict(both=48,strict_only=48,tolerant_only=47,neither=47))
        self.assertEqual(x['held_next20']['n'],95)
        self.assertEqual(x['unobserved_after_reaching'],48)
        self.assertEqual(x['lost_at_end']['n'],143)
        self.assertEqual(x['starts'],dict(n=95,both=48,one=0,neither=47))
        self.assertEqual(x['goals']['every_tested']['n'],164)
        self.assertEqual(x['full_episode_seconds']['wall_s']['total'],9500.)
        self.assertEqual(x['any_local_ever']['yes'],190)
        self.assertEqual(x['any_local_final']['yes'],0)
        self.assertEqual(result['low:coffee_table']['requests'],4)
        self.assertEqual(result['sorting:floor']['requests'],80)

    def test_null_retention(self):
        for item in self.rows['molmo'].values():
            item['event'].update(first_strict=None,strict=False,followed=False,strict20=None,lost=None)
        x = summary.complete(self.roster,self.rows)['molmo']['all']
        for k in ('lost_at_end','held_next20'):
            self.assertEqual(x[k],dict(n=0,yes=0,rate=None))

    def test_false_followup(self):
        self.rows['molmo'][1]['event'].update(followed=True,strict20=False)
        self.assertRaisesRegex(ValueError,'observation mask',summary.complete,self.roster,self.rows)

    def test_deny_short_or_swapped(self):
        self.rows['tbd'][0]['key'] = self.rows['molmo'][0]['key']
        self.assertRaisesRegex(ValueError,'wrong policy',summary.complete,self.roster,self.rows)
        self.rows['tbd'].pop(0)
        self.assertRaisesRegex(ValueError,'complete',summary.complete,self.roster,self.rows)


if __name__=='__main__':
    unittest.main()
