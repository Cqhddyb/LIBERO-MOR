from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import card202 as audit
from card202 import panel, p, holds, api


class RetryAudit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixed = {s:ds for s,ds in holds.load().items() if s in (-1,0,2,3)}
        cls.screen = holds.collect(fixed)
        cls.new,_ = holds.unpack(fixed)
        cls.old = [i for i in range(136) if p.anchor(i)['prior_return'] is not None and i not in holds.withheld()]

    def snapshot(self):
        # Validate the archived sub-block in isolation. This is not a new registration or a panel score.
        examples,clocks,branches = [],{},[]
        for i in self.old:
            receipt = self.screen['ledger'][str(i)]
            row,_ = panel.entry(i,receipt)
            examples.append(row)
            items,clocks[row['parent']],_ = audit.pack(i,receipt,self.new,{})
            branches.extend(items)
        plan = dict(schema=api.VERSION,anchors=examples,policies={k:dict(chunk=panel.CHUNKS[k],profile=panel.PROFILES[k])
                                                               for k in panel.NAMES})
        return plan,panel.starts(self.old),branches,clocks

    def test_historical_compatibility(self):
        plan,starts,branches,clocks = self.snapshot()
        doc = audit.summarize(plan,api.register_starts(plan,starts),starts,branches,self.old,clocks)
        self.assertEqual(len(self.old),12)
        self.assertEqual(doc['starts'],6)
        earlier = panel.previous.check()['paired']['by_return']
        self.assertEqual(doc['by_return'],{k:earlier[k] for k in doc['by_return']})
        self.assertNotIn('paired',doc['scores']['source:tbd']['strict'])
        for key in ('same','switch'):
            self.assertEqual(doc['recorded_clocks'][key]['available']['complete_calls'],6*52)
            self.assertEqual(doc['recorded_clocks'][key]['absent'],0)
        self.assertEqual(doc['recorded_clocks']['hold']['absent'],sum(p.anchor(i)['prior_hold'] is not None for i in self.old))

    def test_no_partial_physical_or_clock_data(self):
        plan,starts,branches,clocks = self.snapshot()
        pin = api.register_starts(plan,starts)
        self.assertRaises(ValueError,audit.summarize,plan,pin,starts,branches[:-1],self.old,clocks)
        clocks[starts[0]['a']].pop('b')
        self.assertRaises(ValueError,audit.summarize,plan,pin,starts,branches,self.old,clocks)

    def test_hold_uses_real_original_not_alias(self):
        for i in (0,111):
            rec = self.screen['ledger'][str(i)]
            d = audit.hold_motion(i,rec,self.new)
            self.assertEqual('clock' in d,i==0)
            self.assertRaises(ValueError,audit.hold_motion,i,dict(rec,original_ticket='0'*64),self.new)
        i = self.old[0]
        rec = self.screen['ledger'][str(i)]
        self.assertRaises(ValueError,audit.pack,i,rec,self.new,{(i,'a'):None})
        self.assertRaises(ValueError,audit.pack,i,dict(rec,after={}),self.new,{})

    def test_unfrozen_refuses_any_evidence(self):
        with TemporaryDirectory() as tmp,patch.object(audit,'HERE',Path(tmp)):
            self.assertIsNone(audit.check()['sensitivity'])
            self.assertRaises(ValueError,audit.check,write=True)
            self.assertRaises(ValueError,audit.check,export=Path(tmp)/'copy')
            (Path(tmp)/'pilot.json').write_bytes(b'{}')
            self.assertRaises(ValueError,audit.check)

    def test_missing_or_foreign_shard(self):
        roster = dict(jobs=[dict(index=i,controller=arm,reuse=None) for i in range(4) for arm in panel.NAMES])
        with patch.object(panel,'locked',return_value=(roster,'mock')):
            self.assertRaises(ValueError,audit.unpack,roster,{('a',-1):[]})
            self.assertRaises(ValueError,audit.unpack,roster,{('a',-1):[],('b',-1):[]})
            def ticket(k):
                return {'slot':k}
            def doc(k):
                return dict(ticket=ticket(k),replay=api.digest(k))
            with patch.object(panel,'ticket',side_effect=ticket),patch.object(panel,'check',return_value={}):
                parts = {('a',-1):[doc(0),doc(2)],('b',-1):[doc(1),doc(3)]}
                _,_,pending = audit.unpack(roster,parts)
                self.assertEqual(pending,[(2,'a'),(2,'b'),(3,'a'),(3,'b')])
                bad = deepcopy(parts)
                bad['b',-1][0] = doc(0)
                self.assertRaises(ValueError,audit.unpack,roster,bad)
                parts['a',0] = [doc(4),doc(6)]
                parts['b',0] = [doc(5),doc(7)]
                self.assertFalse(audit.unpack(roster,parts)[2])
                parts['a',0][0]['replay'] = api.digest(0)
                self.assertRaises(ValueError,audit.unpack,roster,parts)
