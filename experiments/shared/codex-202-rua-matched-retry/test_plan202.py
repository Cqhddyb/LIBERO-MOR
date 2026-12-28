from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import run202 as run
from run202 import panel, p


class RegisteredCrossover(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # This fixed partial snapshot can never issue a physical pilot.
        initial = {s:ds for s,ds in panel.holds.load().items() if s in (-1,0,2,3)}
        cls.doc = panel.holds.collect(initial)

    def test_missing_pairs_block_freeze(self):
        self.assertTrue(self.doc['pending'])
        self.assertRaises(ValueError,panel.assemble,self.doc)
        profiles = panel.profiles()
        self.assertEqual([profiles[k]['chunk'] for k in ('a','b')],[12,10])
        self.assertEqual(len({m['identity']['reset_seed'] for m in profiles.values()}),1)

    def test_no_quarantine_or_historical_reissue(self):
        for i in range(136):
            if i in panel.holds.withheld() or p.anchor(i)['prior_return'] is not None:
                for slot in (2*i,2*i+1):
                    self.assertRaises(ValueError,panel.ticket,slot)
        self.assertRaises(ValueError,panel.key,0,'x')
        self.assertRaises(ValueError,panel.key,4,'b')
        self.assertRaises(ValueError,panel.anchor,True)

    def test_physical_and_question_keys_agree(self):
        seen = set()
        for s,d in self.doc['ledger'].items():
            i = int(s)
            if i in panel.holds.withheld():
                continue
            row,visible = panel.entry(i,d)
            self.assertEqual(row['parent'],visible['motion'])
            self.assertEqual(row['source'],('a','b')[i%2])
            self.assertEqual(set(visible),{'rgb','instruction','motion','horizon'})
            self.assertEqual(visible['rgb'],d['rgb'])
            j = p.anchor(i)['prior_return']
            if j is not None:
                seen.add(j)
                self.assertRaises(ValueError,panel.entry,i,dict(d,first_input='0'*64))
                for arm in ('hold','a','b'):
                    self.assertEqual(row[arm],panel.prior()[j][arm]['ticket']['key'])
        self.assertEqual(len(seen),12)

    def test_stopped_transfer_cannot_create_retry_or_reuse(self):
        import clocks201
        partial = {s:d for s,d in panel.holds.load().items() if s<=7}
        doc = panel.holds.collect(partial,readbacks={6:clocks201.receipts()[6]})
        ids = panel.screening(doc)
        self.assertEqual(len(ids),126)
        self.assertEqual(sum(p.anchor(i)['prior_return'] is not None for i in ids),12)
        self.assertTrue(all(i^1 in ids for i in ids))
        self.assertRaises(ValueError,panel.assemble,doc)
        self.assertRaises(ValueError,panel.screening,dict(doc,withheld=panel.holds.withheld()))
        for i in panel.holds.stop.EXCLUDED:
            for arm in ('a','b'):
                self.assertRaises(ValueError,panel.key,i,arm)
            edited = deepcopy(doc)
            edited['ledger'][str(i)]['status'] = 'new_hold'
            self.assertRaises(ValueError,panel.screening,edited)
        edited = deepcopy(doc)
        del edited['routes']['interrupted7']
        self.assertRaises(ValueError,panel.screening,edited)

    def test_pairing_and_original_hold_mapping(self):
        self.assertRaises(ValueError,panel.starts,[0,3])
        self.assertRaises(ValueError,panel.starts,[1,0])
        d = self.doc['ledger']['111']
        row,_ = panel.entry(111,d)
        self.assertNotEqual(d['original_ticket'],row['hold'])
        self.assertEqual(row['hold'],p.hold_key(p.anchor(111)))
        self.assertEqual(panel.starts([110,111])[0]['b'],row['parent'])

    def test_scaffold_no_pilot_or_ticket_reopening(self):
        jobs = []
        for i in (0,1,2,3):
            m = p.anchor(i)
            for arm in panel.NAMES:
                jobs.append(dict(controller=arm,index=i,reuse=None,key=panel.key(i,arm),parent=m['receipt'],
                                 rgb=self.doc['ledger'][str(i)]['rgb']))
        with TemporaryDirectory() as tmp, patch.object(panel,'locked',return_value=({'jobs':jobs},'mock')):
            root = Path(tmp)/'work'
            self.assertEqual(panel.slots('a',-1),[0,2])
            self.assertEqual(panel.slots('b',-1),[1,3])
            self.assertEqual(panel.slots('b',0),[5,7])
            self.assertRaises(ValueError,run.session,root,'x',-1)
            self.assertRaises(ValueError,run.session,root,'a',True)
            self.assertRaises(ValueError,run.authorize,root,'a',-1,'old')
            self.assertRaises(FileNotFoundError,run.authorize,root,'b',0,None)
            root.mkdir()
            (root/panel.ticket(0)['key']).mkdir()
            self.assertRaises(ValueError,run.authorize,root,'a',-1,None)
            run.session(root,'b',-1).mkdir()
            self.assertRaises(ValueError,run.authorize,root,'b',-1,None)
