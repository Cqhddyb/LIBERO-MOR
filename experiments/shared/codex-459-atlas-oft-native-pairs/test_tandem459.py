"""Synthetic status and lifecycle checks. No actual service, attempt, lease or simulator."""
from io import BytesIO
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parent))
from test_duplex459 import fixture, Memory
import standby459 as s
import tandem459 as t


def sample(ts):
    def machine(name):
        return dict(alias=name,status='online',allowed=True,tier='preferred',has_distributed_job=False,
                    health=dict(ok=True,level='healthy'),total_gpus=2,allowed_gpus=[0,1],usable_free_gpus=[0,1],
                    blocked_gpus=[],my_occupied_gpus=[],leased_gpus=[],cooling_down_gpus=[],no_egl_gpus=[0],
                    exclusive_allocatable_count=2,effective_allocatable_count=2,max_gpus_cap=None)
    return dict(ok=True,monitor_online=True,generated_at=ts,recommended_nodes=[machine(k) for k in s.ROLES],
                policy=dict(preferred_hosts=list(s.ROLES),blocked_hosts=[],blocked_gpus={},updated_at=1,
                            mode='strict_preferred_only',version=2))


class Capacity(unittest.TestCase):
    def setUp(self):
        self.endpoints = {k:k for k in s.ROLES}
        self.m = s.Window(self.endpoints,self.endpoints.get,lambda *args:True)

    def feed(self):
        for i in range(0,120,10):
            self.assertIsNone(self.m.observe(sample(i),i))

    def test_need_both(self):
        self.feed()
        self.assertEqual(self.m.observe(sample(120),120),dict(policy=[0,1],physics=[1]))
        self.assertIsNone(self.m.observe(sample(120),121))
        self.assertIsNone(self.m.observe(sample(260),260))

    def test_no_inheritance(self):
        for changes in (dict(has_distributed_job=True),dict(leased_gpus=[dict(gpu=1)]),
                        dict(cooling_down_gpus=[dict(gpu=1)]),dict(allowed_gpus=[0]),dict(blocked_gpus=[1]),
                        dict(my_occupied_gpus=[1]),dict(max_gpus_cap=1,remaining_quota=0),dict(allowed=False)):
            self.m.reset()
            self.feed()
            v = sample(120)
            v['recommended_nodes'][1].update(changes)
            self.assertIsNone(self.m.observe(v,120))
            self.assertIsNone(self.m.observe(sample(130),130))
        self.m.reset()
        self.feed()
        v = sample(120)
        v['policy']['updated_at'] = 2
        self.assertIsNone(self.m.observe(v,120))

    def test_stale_alias_and_individual_rotation(self):
        self.feed()
        v = sample(120)
        v['policy']['blocked_gpus']['policy'] = [0]
        self.assertEqual(self.m.observe(v,120)['policy'],[1])
        self.assertEqual(self.m.observe(sample(130),130)['policy'],[1])
        self.assertRaises(ValueError,self.m.observe,sample(131),155)
        self.assertIsNone(self.m.observe(sample(159),159))
        self.endpoints['physics'] = 'policy'
        self.assertRaises(ValueError,self.m.observe,sample(160),160)


class Lifecycle(unittest.TestCase):
    def setUp(self):
        x,self.trials = fixture()
        self.plan,self.hello = x.plan,x.handshake
        self.log = Memory()
        self.events = []
        self.valid = True
        self.refuse = None
        for obj,key,value in ((t.wire,'PLAN',t.pin(self.plan)),(t.host,'roster',lambda k:(self.plan,self.trials)),
                              (t.wire,'coordinate',self.run_pair)):
            p = patch.object(obj,key,value)
            p.start()
            self.addCleanup(p.stop)
        self.services = t.identities(self.plan,self.trials)

    def check(self,stage):
        if self.refuse==stage:
            raise TimeoutError('watchdog expired')

    def start(self,role):
        self.assertIn(self.services[role],self.log.db)
        self.events.append('start '+role)
        proc = SimpleNamespace(role=role,stdin=BytesIO(),stdout=BytesIO(self.hello+b'ok\n'),status=None)
        proc.poll = lambda:proc.status
        return proc

    def finish(self,role,proc):
        self.events.append('end '+role)
        proc.status = 1 if self.refuse=='exit' else 0
        return True

    def run_pair(self,kit,source,sink,hello,journal,guard,send):
        self.assertEqual(hello,self.hello)
        self.assertEqual(send(b'test\n'),b'ok\n')
        return dict(seal=t.pin('synthetic'))

    def run_once(self):
        return t.once(None,self.log,self.services,self.check,self.start,lambda *_:self.valid,self.finish,
                      lambda p:self.events.append('interrupt '+p.role))

    def test_joint_close(self):
        self.run_once()
        self.assertEqual(self.events,['start policy','start physics','end physics','end policy'])
        self.assertTrue(all(len(row)==4 for row in self.log.db.values()))
        self.assertRaises(ValueError,self.run_once)
        self.assertEqual(len(self.events),4)

    def test_no_host_before_policy_attestation(self):
        self.valid = False
        self.assertRaises(ValueError,self.run_once)
        self.assertEqual(self.events,['start policy','interrupt policy'])
        self.assertEqual(list(self.log.db),[self.services['policy']])

    def test_lost_permit_or_abnormal_exit(self):
        for stage in ('active','close-physics','exit','closed'):
            self.log,self.events,self.refuse = Memory(),[],stage
            self.assertRaises(ValueError if stage=='exit' else TimeoutError,self.run_once)
            self.assertTrue(all(len(row)==3 for row in self.log.db.values()))
            if stage!='closed':
                self.assertEqual(self.events[-2:],['interrupt physics','interrupt policy'])
            self.assertRaises(ValueError,self.run_once)

    def test_cant_reuse_old_or_change_service(self):
        self.services['physics'] = self.services['policy']
        self.assertRaises(ValueError,self.run_once)
        self.assertEqual(self.events,[])
        self.assertRaises(ValueError,t.identities,self.plan,self.trials[::-1])


if __name__=='__main__':
    unittest.main()
