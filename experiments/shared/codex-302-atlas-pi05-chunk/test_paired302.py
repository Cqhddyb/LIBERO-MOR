"""Synthetic data only. Never relax an actual input or send a participant request."""
from copy import deepcopy
from io import BytesIO
import json
from pathlib import Path
import sys
from types import SimpleNamespace
from unittest.mock import patch
import unittest

import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parent))
import host302 as host
from host302 import link, o, pin, digest, client, calibration
import vla_diag_atlas_entry as entry


class Sink:
    """Bounded dry-run verifier. Do not store copies of a 224-packet stream."""
    def __init__(self):
        self.closed = False
        self.count = 0
    def write(self,b):
        if self.closed:
            raise ValueError('closed')
        self.count += 1
        return len(b)
    def flush(self):
        pass
    def close(self):
        self.closed = True


class Stream:
    def __init__(self,records):
        self.records = iter(records)
    def read(self,n):
        return next(self.records,b'')
    readline = read


class Pair(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.roster = entry.inventory('pilot')
        cls.plan = link.prepare(cls.roster,'pair')
        cls.spec = client.contract(calibration.p.INTERFACE)

    def test_keys(self):
        jobs = self.plan['tickets']+link.prepare(self.roster,'rest')['tickets']
        self.assertEqual([t['slot'] for t in jobs],list(range(12)))
        self.assertEqual(len({j['key'] for j in jobs}),12)
        for t in jobs:
            host.trial_for(self.roster[t['request']],t,self.plan['identity'])
        with self.assertRaises(ValueError):
            host.trial_for(self.roster[jobs[0]['request']],jobs[1],self.plan['identity'])

    def test_warm(self):
        seq = list(link.sequence(self.roster,self.plan))
        self.assertEqual(sum(s is None for s in seq),4)
        self.assertEqual(len(seq),4+3+224)
        for key,i in zip(('warm','direct','next'),(1,3,4)):
            b = client.encode(calibration.frame(key),self.spec)
            self.assertEqual(link.packet(BytesIO(b),seq[i]),b)
        self.assertEqual(link.packet(BytesIO(link.RESET),None),link.RESET)

    def test_wrong_packet(self):
        data = client.encode(calibration.frame('direct'),self.spec)
        for b in [data[:-1],data.replace(b'"state":',b'"goal":')]:
            with self.assertRaises(ValueError):
                link.packet(BytesIO(b),dict(text='Move the toy to the tray.',first=None))
        with self.assertRaises(ValueError):
            link.packet(BytesIO(data),dict(text='Move the toy to the tray.',first=pin('wrong')))
        with self.assertRaises(ValueError):
            link.packet(BytesIO(data),None)

    def test_chunks(self):
        a = np.linspace(-1,1,35,dtype='<f4').reshape(5,7)
        a[0,6] = -0.
        self.assertEqual(link.block(dict(chunk=a.tolist(),ms=1.5)),a.tobytes())
        for x in (a.tolist()*2, [[0]*6]*5,[[False]*7]*5,[[2]*7]*5,[[float('nan')]*7]*5):
            with self.assertRaises(ValueError):
                link.block(dict(chunk=x,ms=1.5))

    def test_whole_pair_in_memory(self):
        # Replace the sequence generator only for these artificial fields. Real warm-up packets
        # and the archived camera commitments are checked in the other tests.
        image = b'K'*(2*link.SIZE)
        actions = [[.125,-.5,.25,-.125,0.,.125,-.125]]*5
        response = dict(chunk=actions,ms=4.0)
        binary = link.block(response)
        sequence = deepcopy(list(link.sequence(self.roster,self.plan)))
        hello = dict(interface=calibration.p.INTERFACE,file_sha256=calibration.ADAPTER)
        line = lambda x: json.dumps(x).encode()+b'\n'
        queries,answers = [],[line(hello)]
        for request in sequence:
            if request is None:
                queries.append(link.RESET)
                answers.append(line(dict(reset=True)))
                continue
            head = o.header(request['text'])
            if 'warm' in request:
                request['warm'].update(commands=digest(binary),rgb=[digest(image[:link.SIZE])]*2)
            elif request['first'] is not None:
                request['first'] = digest(head+image)
            queries.extend([head,image]);answers.append(line(response))
        def run(r):
            a,b = [SimpleNamespace(stdin=Sink(),stdout=Stream(seq)) for seq in (queries,r)]
            with patch.object(link,'sequence',return_value=sequence):
                measured = link.bridge(self.roster,self.plan,a,b)
            self.assertTrue(a.stdin.closed and b.stdin.closed)
            self.assertEqual((a.stdin.count,b.stdin.count),(232,231))
            return measured
        out = run(answers)
        self.assertEqual([len(t['packets']) for t in out['trials']],[112,112])
        self.assertEqual([t['actions'] for t in out['trials']],[digest(binary*112)]*2)
        for bad in [answers[:-1],answers+[b'1'],[line(dict(hello,file_sha256=pin('other')))]+answers[1:]]:
            with self.assertRaises(ValueError):
                run(bad)

    def test_transport_rejects_misroute(self):
        peer = SimpleNamespace(spec=self.spec,queue=[],reset=lambda:None)
        obs = calibration.frame('direct')
        fake = dict(task=dict(instruction=obs['instruction']),expected=dict(rgb={}))
        tap = host.Measured(peer,fake,dict(packet=pin('unseen')))
        tap.reset()
        with self.assertRaises(ValueError):
            tap.predict(obs)
        with self.assertRaises(ValueError):
            tap.reset()
        with self.assertRaises(ValueError):
            tap.confirm(np.zeros((560,7),np.float32))


if __name__=='__main__':
    unittest.main()
