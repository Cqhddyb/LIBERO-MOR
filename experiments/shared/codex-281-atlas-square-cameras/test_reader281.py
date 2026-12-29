"""Check the independent public reader without starting an environment."""
from copy import deepcopy
import json
import unittest

import audit281 as api


class TestReader(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan,cls.table = api.inputs()
        cls.lead = api.read(api.HERE/'pilot.json.gz')
        cls.frames = {}
        for row in cls.lead:
            q = row['ticket']['request']
            front,wrist = (row['first']['views'][c]['fields']['color'] for c in (api.FRONT,api.WRIST))
            cls.frames[q] = dict(request=q,reset=row['reset'],front=front,wrist=wrist)

    def test_first_four_surfaces(self):
        self.assertEqual(api.pin(self.lead),api.PILOT)
        for receipt,(ticket,j) in zip(self.lead,self.table[:16],strict=True):
            api.capture(receipt,ticket,j)
        with self.assertRaises(ValueError):
            api.recount(self.plan,self.table,self.lead)
        with self.assertRaises(ValueError):
            api.capture(self.lead[1],*self.table[0])

    def test_malformed_input(self):
        for fields in (['trace'],['end'],['after'],['reset'],['ticket','key'],['second','mask'],
                       ['second','views',api.WRIST,'fields','depth']):
            row = deepcopy(self.lead[0])
            obj = row
            for name in fields[:-1]:
                obj = obj[name]
            obj[fields[-1]] = 'e'*64
            with self.assertRaises(ValueError):
                api.capture(row,*self.table[0])
        with self.assertRaises(ValueError):
            json.loads('{"mask":"x","mask":"y"}',object_pairs_hook=api.unique)

    def test_probe(self):
        first = list(self.frames.values())[:4]
        self.assertEqual(api.match(self.frames,first[::-1],False),1)
        for bad in (first[:3],first[:3]+first[:1],list(self.frames.values())[1:5],
                    [dict(q,front=first[0]['wrist'],wrist=first[0]['front']) for q in first],
                    [dict(q,front=api.pin(4)) for q in first],[dict(q,goal='x') for q in first]):
            with self.assertRaises(ValueError):
                api.match(self.frames,bad,False)
        with self.assertRaises(ValueError):
            api.match(self.frames,first,True)

    def test_whole_group_exclusion(self):
        rows = []
        for t,j in self.table:
            sample = deepcopy(self.lead[0]['first'])
            sample['views'][api.FRONT]['fields']['color'] = api.pin(t['slot'])
            sample['pixels'] = [86,86,85 if t['slot']==1 else 86,86,0]
            rows.append(dict(ticket=t,trace=j['trace'],reset=j['reset'],end=j['end'],after=j['end'],
                             first=sample,second=sample,samples=0,engine='mesa-llvmpipe'))
        result,index = api.recount(self.plan,self.table,rows)
        self.assertEqual(result['below_threshold'],{'1':[2]})
        self.assertEqual(result['admitted']['all']['requests'],600)
        self.assertEqual(api.match(index,list(index.values()),True),151)
        rows[-1]['first']['pixels'][3]=90
        with self.assertRaisesRegex(ValueError,'instruction changed'):
            api.recount(self.plan,self.table,rows)

    @unittest.skipUnless(api.REST,'remaining evidence not yet sealed')
    def test_external_rejection_even_when_predictions_match(self):
        report,frames = api.verified()
        a = api.evaluator()
        protocol = api.pin('synthetic empty actions')
        logs = [dict(v,protocol=protocol,atoms=dict.fromkeys(a.ATOMS,'0'*560),
                     fingers=dict.fromkeys(a.FINGERS,'0'*560)) for v in frames.values()]
        self.assertEqual(api.match(frames,logs,True),151)
        for row in logs[:4]:
            row['front'] = api.pin('one wrong but internally constant view')
        # Pairwise consistency alone cannot catch a coherent camera substitution.
        self.assertEqual(a.score(self.plan['manifest'],api.MANIFEST,logs,protocol)['strict'],0)
        with self.assertRaisesRegex(ValueError,'different front'):
            api.match(frames,logs,True)
        self.assertIsNone(report['score'])
