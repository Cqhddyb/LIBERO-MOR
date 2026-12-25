import copy
import json
import unittest

from placement_controls import HERE, controls, counts, sha


class Calibration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.jobs=controls()
        cls.raw=(HERE/'controls.json').read_bytes().replace(b'\r\n',b'\n')
        cls.receipt=json.loads(cls.raw)

    def test_published(self):
        self.assertEqual(sha(self.raw),'65895aa885aec8aa41022f48fea39c135834029902a23b9af900fd9e38e837d8')
        s=counts(self.receipt['rows'],self.jobs)
        self.assertEqual(s,self.receipt['summary'])
        self.assertEqual((s['totals']['n'],s['totals']['negative_n']),(80,80))
        self.assertEqual(s['totals']['both_supported'],32)

    def test_site_membership_does_not_prove_contact(self):
        one=copy.deepcopy(self.receipt['rows'][0])
        one['window']=['3'*10,'0'*10,'0'*10,'1'*10]
        one['goal']=True
        s=counts([one],self.jobs[:1])['totals']
        self.assertEqual((s['both_goals'],s['both_supported'],s['native_without_sustained_contact']),(1,0,1))
        one['window']=['2'*10,'0'*10,'0'*10,'3'*10]
        one['goal']=one['strict']=one['tolerant']=False
        self.assertEqual(counts([one],self.jobs[:1])['totals']['region_or_on'],1)

    def test_reject_mutations(self):
        row=self.receipt['rows'][0]
        for changes in (dict(sim_s=1),dict(blocked_s=.5),dict(calls=1),dict(window=['1'*10]*3),
                        dict(handover='copy'),dict(request_id='copy'),dict(goal=not row['goal']),dict(frames=[])):
            with self.assertRaises(ValueError): counts([dict(row,**changes)],self.jobs[:1])
        with self.assertRaises(ValueError): counts([row],self.jobs)
