"""Synthetic transport only; no simulator, scene execution, or model access."""
from copy import deepcopy
from pathlib import Path
import sys
import tempfile
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import run_hold339 as run
from run_hold339 import audit, oc, pin, encode


def fake(n):
    """Exercise the real dual-call host, including each non-camera tick."""
    camera, private, positions, seen = [], [], [], [[], []]
    text = 'synthetic motion'
    registration = oc.plan(0, pin(['synthetic',n]), text, pin('first'), pin('second'))
    def view(t):
        xyz = np.array([t*.00073, t*.00031, .3], np.float64)
        if t:
            positions.append(xyz.tolist())
        raw = dict(zip(oc.INPUTS[2:], (xyz, np.array([0.,0.,0.,1.]), np.array([.01,-.01]))))
        def capture():
            camera.append(t)
            return {**raw, oc.INPUTS[0]:np.full(oc.SHAPE,t%256,np.uint8),
                    oc.INPUTS[1]:np.full(oc.SHAPE,255-t%256,np.uint8)}
        return run.HoldView(raw, capture, private, t, n, text)
    def upper(packet):
        seen[0].append(packet.arrays()[2].tolist())
        return packet.digest(), True, np.zeros((10,7),np.float32)
    def lower(packet):
        seen[1].append(packet.arrays()[2].tolist())
        return packet.digest(), np.zeros((10,7),np.float32)
    with tempfile.TemporaryDirectory() as root:
        _,wire = oc.execute(root, registration, 'takeover', text, view(0), lambda _:view(len(positions)+1),upper,lower)
    return private,positions,wire,text,n,camera,seen


class Proprioception(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.runs = {n:fake(n) for n in (1,2)}

    def test_freshness(self):
        for n,(raw,positions,wire,text,_,camera,seen) in self.runs.items():
            self.assertEqual(camera,list(range(0,280,10)))
            self.assertEqual(seen[0],seen[1])
            for i,values in enumerate(seen[0]):
                expected = raw[i]['state'].copy()
                if i in range(15,15+n):
                    self.assertNotEqual(expected[1],raw[14]['state'][1])
                    expected[1] = raw[14]['state'][1]
                self.assertEqual(values,expected)
            proof = run.reconstruct(raw,positions,wire,text,n)
            trial = dict(wire=wire,dy=[s[1]-seen[0][14][1] for s in seen[0][14:21]])
            self.assertEqual(audit.validate_sensor(trial,proof,n)['max_age_s'],n/2)

    def test_reconstruct_rejects_other_changes(self):
        for change in ('clock','receipt','position','source','other','front','wrist','vector','language'):
            raw,p,w,text,n = deepcopy(self.runs[2][:5])
            if change == 'clock': w['rows'][10]['tick'] += 1
            if change == 'receipt': w['rows'][15]['packet'] = w['rows'][14]['packet']
            if change == 'position': p[139][1] += .001
            if change == 'source': raw[16]['source'] = 150
            if change == 'other': raw[15]['state'][7] += .03
            if change in ('front','wrist'): raw[16][change] = raw[14][change]
            if change == 'vector': raw[16]['state'][1] = raw[14]['state'][1]
            if change == 'language': text = 'modified'
            with self.subTest(change=change), self.assertRaises(ValueError):
                run.reconstruct(raw,p,w,text,n)

    def test_wrong_schedule(self):
        raw,p,w,text,n = self.runs[2][:5]
        proof = run.reconstruct(raw,p,w,text,n)
        trial = dict(wire=w, dy=audit.delivered(proof['measured_dy'],n))
        for change in ('raw','sent','age','live','fresh','absent'):
            r,m = deepcopy((trial,proof))
            if change == 'raw': m['measured_dy'][4] += .001
            if change == 'sent': r['dy'][2] = m['measured_dy'][2]
            if change == 'age': m['source_ticks'][15] = 150
            if change == 'live': m['live'][16] = r['wire']['rows'][16]['packet']
            if change == 'fresh': m['live'][17] = m['live'][16]
            if change == 'absent': m['live'].pop()
            with self.subTest(change=change), self.assertRaises(ValueError):
                audit.validate_sensor(r,m,n)
        for bad in (0,3,True,1.0,None):
            with self.assertRaises(ValueError):
                audit.delivered(proof['measured_dy'],bad)

    def test_enrollment(self):
        jobs = run.contract()['jobs']
        originals = audit.clean.tickets()
        self.assertEqual(len(set(j['key'] for j in jobs+originals+audit.old.tickets())),64)
        for j,b in zip(jobs,originals*2,strict=True):
            self.assertEqual(j['id'],b['id']+str(j['count']))
            self.assertEqual(j['clean_key'],b['key'])
            self.assertNotEqual(j['registration']['start'],b['registration']['start'])
            self.assertEqual(dict(j['registration'],start=b['registration']['start']),b['registration'])
        self.assertEqual(len(audit.reference()[0]),16)
        for size in (0,16,31,33):
            doc = dict(schema=audit.SCHEMA,clean=audit.CLEAN,jobs=pin(jobs),trials=[{}]*size)
            with self.assertRaises(ValueError):
                audit.verify(doc,pin(doc))

    def test_comparison(self):
        def record(n):
            private,p,w,text,_ = self.runs[n][:5]
            sensor = run.reconstruct(private,p,w,text,n)
            trial = dict(id='0pD'+str(n),start=pin('synthetic'),wire=w,choice={},events={},
                         online=dict(state_trace=[pin(t) for t in range(280)]))
            return deepcopy(dict(trial=trial,sensor=sensor))
        first,second = record(1),record(2)
        self.assertEqual(audit.between(first,second)['command'],{'first':None,'ticks':0})
        for field in ('prefix','state','live','wrong'):
            alt = deepcopy(second)
            if field == 'prefix': alt['trial']['wire']['rows'][15]['applied'][0] = pin('new')
            if field == 'state': alt['trial']['online']['state_trace'][170] = pin('bad')
            if field == 'live': alt['sensor']['live'][16] = pin('bad')
            if field == 'wrong': alt['trial']['id'] = '2rB2'
            with self.subTest(field=field), self.assertRaises(ValueError):
                audit.between(first,alt)

    def test_opportunity_counts(self):
        self.assertIsNone(audit.tally(['both_pass']*4)['rescue']['fraction'])
        self.assertIsNone(audit.tally(['gain']*4)['harm']['fraction'])
        self.assertEqual(audit.tally(['gain','loss','both_pass','both_pass'])['harm']['fraction'],1/3)
        with self.assertRaises(ValueError): audit.tally(['gain','loss','both_fail',None])
