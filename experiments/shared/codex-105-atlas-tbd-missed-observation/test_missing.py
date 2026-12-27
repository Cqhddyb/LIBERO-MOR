from collections import deque
from copy import deepcopy
import unittest
import numpy as np

import missing as m
from run_sensor import jobs, gate


def sample(i):
    return {m.CAM:np.full((256,256,3),i,np.uint8), m.WRIST:np.full((256,256,3),128-i,np.uint8),
            m.POS:np.array([i,.01*i,.542]),m.FINGERS:np.array([.01,-.01]),m.QUAT:np.array([1.,0,0,0]),
            m.TEXT:m.references()[0][0].prompt}


class Fake:
    def __init__(self):
        self.spec=m.SPEC
        self.queue=deque()
        self.seen=[]

    def predict(self,view):
        self.seen.append(deepcopy(view))

    def reset(self):
        self.queue.clear()


class Missed(unittest.TestCase):
    def test_single_request_isolation_and_zero(self):
        for j in jobs('development')[:3]:
            c=Fake()
            proxy=m.MissedUpdate(c,j['mode'])
            proxy.reset()
            for i in range(24):
                v=sample(i)
                proxy.predict(v)
                self.assertEqual(m.packet(v,m.SPEC),m.packet(sample(i),m.SPEC))
                expected=m.hold(v,sample(3),j['mode']) if i==4 else v
                self.assertEqual(m.packet(c.seen[-1],m.SPEC),m.packet(expected,m.SPEC))
            self.assertTrue(m.delivered(proxy.data,j))
            self.assertEqual(proxy.data['zero_packet'],proxy.data['current_packet'])
            self.assertEqual(proxy.data['changed_pixels'],None if j['mode']=='eef_y' else 65536)
            with self.assertRaises(ValueError):
                proxy.reset()

    def test_frozen_and_disjoint_shards(self):
        seen=[]
        for part,n in [('development',6),('other_starts',24)]:
            for shard in [0,1]:
                a=jobs(part,shard)
                self.assertEqual(len(a),n)
                self.assertTrue(all((j['init']==1)==(part=='development') for j in a))
                seen.extend(r['key'] for r in a)
        self.assertEqual(len(set(seen)),60)
        self.assertFalse(set(seen)&{r['key'] for r in m.core.locked()['jobs']})

    def test_no_response_still_eligible_and_no_effect_invalid(self):
        ref=m.core.control_ledger()['rows'][0]
        for j in jobs('development')[:3]:
            for identical in [False,True]:
                old,now=sample(1),sample(1 if identical else 2)
                data=m.evidence(now,old,m.hold(now,old,j['mode']),j['mode'])
                r=dict(job=j,sensor=data,actions=ref['actions'],detail=ref['detail'])
                e=m.effect(r,ref)
                self.assertEqual(e['status'],'invalid' if identical else 'eligible')
                self.assertIsNone(e['first_changed'])
                self.assertFalse(e['first_chunk_changed'])

    def test_extra_changes_and_nonidentical_prefix(self):
        j=jobs('development')[2]
        old,now=sample(1),sample(2)
        data=m.evidence(now,old,m.hold(now,old,j['mode']),j['mode'])
        ref=m.core.control_ledger()['rows'][0]
        r=dict(job=j,sensor=data,actions=deepcopy(ref['actions']),detail=ref['detail'])
        r['actions'][47][2]=.0123
        self.assertIn('prior_commands_differ',m.effect(r,ref)['reasons'])
        data['delivered'][m.CAM]='0'*64
        with self.assertRaises(ValueError):
            m.delivered(data,j)
        with self.assertRaises(ValueError):
            m.hold(dict(now,score=True),old,'wrist')

    def test_admission_is_about_delivery(self):
        rows=[dict(job=j,sensor={k:'a' for k in ('previous','current','previous_packet','current_packet')},
                   effect=dict(status='eligible')) for j in jobs('development')]
        gate(rows)
        rows[1]['sensor']['current_packet']='b'
        with self.assertRaises(ValueError):
            gate(rows)
        rows[1]['sensor']['current_packet']='a'
        for r in rows[1::3]:
            r['effect']['status']='invalid'
        with self.assertRaises(ValueError):
            gate(rows)
