"""Offline integration and refusal tests. No policy worker, simulator or device."""
from contextlib import contextmanager
from copy import deepcopy
from types import SimpleNamespace
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import numpy as np
import run245 as r
from vla_diag import PROP, EXT, WRIST


class Inputs:
    def __init__(self):
        self.env = self
        self.ticks = 0
        self.obs = {k:np.zeros(n) for k,n in PROP.items()}
        self.obs.update({k:np.full((256,256,3),i,dtype=np.uint8) for i,k in enumerate((EXT,WRIST))})
        self.obs['forbidden'] = 'never a policy input'

    def _get_observations(self):
        return self.obs

    def get_sim_state(self):
        return [self.ticks/20]

    def step(self,u):
        self.ticks += 1
        return self.obs,None,None,None

    def _check_success(self):
        return 521<=self.ticks<=545


class Observer:
    def __init__(self,env,scene,goal):
        self.atoms = scene.detail(goal)['predicates']
        self.bodies = [k+'_1' for k in scene.objects]
        self.sample = [0.,0.,0.,0.,0.,1.]
        self.poses = {k:[self.sample] for k in self.bodies}
        self.gripper,self.fingers,self.satisfied,self.robot_touch = [],[],[],[]
        self.env = env
        self.clock = r.metrics.EpisodeClock()
        self.clock.mark(0.)

    def tick(self,g):
        self.fingers.append({})
        self.gripper.append(float(g))
        self.satisfied.append(self.env._check_success())
        self.robot_touch.append([])
        for k in self.poses:
            self.poses[k].append(self.sample)
        self.clock.mark(self.env.ticks/20)


class Synthetic:
    def __init__(self,h,prompt):
        self.h,self.prompt = h,prompt
        self.spec = dict(uses_proprio=True,uses_language=True,rgb_views=[EXT,WRIST],native_replan_horizon=h)
        self.calls = None

    def reset(self):
        self.calls = 0

    def predict(self,packet):
        if set(packet)!={*PROP,EXT,WRIST,'instruction'} or packet['instruction']!=self.prompt:
            raise ValueError('unexpected fields')
        self.calls += 1
        return np.full((self.h,7),self.calls/100,np.float32),1.0


def fixture(name,i):
    scene,record,tag = r.branch(name,i)
    h = r.locked()['profiles'][name]['horizon']
    worker = Synthetic(h,record['task']['instruction'])
    def codes(env,rec,s):
        return [3 if env._check_success() and k in record['task']['goal'].split('-') else 0 for k in r.sim.ATOMS]
    with patch.object(r.control,'Recorder',Observer),patch.object(r.sim,'atom_codes',codes),\
            patch.object(r.sim,'check_sim_healthy',lambda _:None):
        tape,x,states,online = r.episode(Inputs(),scene,record,client=worker)
        again,y,history,none = r.episode(Inputs(),scene,record,replay=tape)
    if not (tape.tobytes()==again.tobytes() and x==y and states==history and none is None and worker.calls==(559//h)+1):
        raise ValueError('inconsistent round trip')
    return dict(ticket=tag,physical=x,hardware=r.DEVICE,exclusive_at_end=True,replay=r.pin(y),**online[-1])


class Native(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = {name:[fixture(name,i) for i in r.ids(-1)] for name in r.POLICIES}

    def exercise_runner(self, name, refuse=False):
        # Use the real run()/authorize() sequence, not just the episode loop. No CUDA or simulator.
        self.assertIs(r.exclusive_device,r.native.base.sim.exclusive_device)
        manager = r.native.gate if name=='molmo' else r.native.second
        expected = r.native.gate.ENTRY if name=='molmo' else r.native.base.gate.NATIVE.entry
        synthetic = {'adapter':name}
        roster = deepcopy(r.locked())
        profile = roster['profiles'][name]
        profile['profile'] = r.pin(synthetic)
        client = SimpleNamespace(spec={'native_replan_horizon':profile['horizon']})
        path = []

        @contextmanager
        def device(index):
            path.append('device')
            self.assertEqual(index,7)
            if refuse:
                raise RuntimeError('device unavailable')
            yield 9
            path.append('unlock')

        @contextmanager
        def worker(entry,python,dependencies):
            self.assertEqual((entry,python,dependencies),(expected,'fake-python','fake-packages'))
            path.append('worker')
            yield client
            path.append('shutdown')

        def probe(c,gpu):
            self.assertEqual((c,gpu),(client,7))
            path.append('probe')
            return synthetic

        def issue(folder,policy,i,c,egl,gpu):
            self.assertEqual((folder,policy,c,egl,gpu),(root/name,name,client,9,7))
            self.assertEqual(r.read(folder/'session--1'/'synthetic.json'),synthetic)
            path.append(i)
            return {'test':i}

        with TemporaryDirectory() as tmp, patch.object(r,'HERE',Path(tmp)), \
                patch.object(r,'locked',return_value=roster), patch.object(r.native,'hardware',return_value=r.DEVICE), \
                patch.object(r.native.g,'configure',return_value=r.native.g.prior()['stack']), \
                patch.object(r.native.g.p,'verify_assets',return_value=r.native.first.ASSETS), \
                patch.object(r,'exclusive_device',device), patch.object(r.sim,'policy_worker',worker), \
                patch.object(manager,'profile',probe), patch.object(r,'issue',issue), patch('builtins.print'):
            root = Path(tmp).resolve()/'scratch'
            permit = dict(group='pilot',plan=r.PLAN,audit=r.AUDIT,device=r.DEVICE,pilot=None)
            r.save(Path(tmp)/'grant-pilot.json',permit)
            args = SimpleNamespace(run=root,policy=name,shard=-1,gpu=7,worker_python='fake-python',
                                   dependencies='fake-packages',release=r.pin(permit))
            folder = root/name/'session--1'
            if refuse:
                self.assertRaisesRegex(RuntimeError,'device unavailable',r.run,args)
                self.assertEqual([x.name for x in folder.iterdir()],['assigned.json'])
                self.assertEqual(path,['device'])
            else:
                r.run(args)
                self.assertEqual(path,['device','worker','probe',*r.ids(-1),'shutdown','unlock'])
                docs = [{'test':i} for i in r.ids(-1)]
                self.assertEqual(r.read(folder/'receipts.json'),docs)
                self.assertEqual(r.read(folder/'complete.json'),r.pin(docs))
            self.assertEqual(r.read(folder/'assigned.json'),r.assignment(name,-1))
            self.assertRaisesRegex(ValueError,'pilot closed',r.run,args)
            self.assertEqual(path.count('device'),1)

    def test_top_level_both_policy_entries(self):
        for name in r.POLICIES:
            with self.subTest(name=name):
                self.exercise_runner(name)

    def test_no_worker_or_reissue_after_predevice_refusal(self):
        self.exercise_runner('molmo',refuse=True)

    def test_unique_paired_slices(self):
        keys = set()
        for s in range(-1,16):
            positions = r.ids(s)
            self.assertEqual(len(positions),4 if s==-1 else 12 if s<13 else 10)
            for i in positions:
                self.assertIn(i^1,positions)
                for name in r.POLICIES:
                    _,rec,tag = r.branch(name,i)
                    self.assertEqual(rec['task']['start_id'],r.branch(name,i^1)[1]['task']['start_id'])
                    keys.add(tag['key'])
        self.assertEqual(len(keys),380)
        for s in (True,16,-2):
            self.assertRaises(ValueError,r.ids,s)
        self.assertRaises(ValueError,r.branch,'tbd',-1)

    def test_command_digest_and_tail(self):
        blocks = np.zeros((47,12,7),dtype=np.float32)
        tape = blocks.reshape(-1,7)[:560].copy()
        a = r.transport(blocks,tape,12)
        self.assertEqual(a['used'],[12]*46+[8])
        blocks[-1,8,0]=0.25
        b = r.transport(blocks,tape,12)
        self.assertEqual(a['submitted'],b['submitted'])
        self.assertNotEqual(a['native'],b['native'])
        blocks[-1,7,0]=-0.0
        self.assertRaises(ValueError,r.transport,blocks,tape,12)
        self.assertRaises(ValueError,r.transport,blocks[:-1],tape,12)

    def test_dual_source_round_trip_and_accounting(self):
        for name,rows in self.rows.items():
            for i,row in zip(r.ids(-1),rows,strict=True):
                event = r.check(name,i,row)
                self.assertTrue(event['lost'] and event['followed'])
                self.assertFalse(event['strict20'] or event['strict'])
                self.assertEqual(event['first_strict'],530)
                self.assertEqual(len(row['inputs']),56 if name=='molmo' else 47)
                self.assertEqual(row['online']['clock']['full']['sim_s'],28.0)
        self.assertEqual(r.compare_inputs(self.rows),r.compare_inputs({k:v[::-1] for k,v in self.rows.items()}))

    def test_reject_mismatched_or_unpaired_packets(self):
        bad = deepcopy(self.rows)
        bad['tbd'][1]['inputs'][0] = '0'*64
        self.assertRaises(ValueError,r.compare_inputs,bad)
        self.assertRaises(ValueError,r.compare_inputs,{k:v[1:] for k,v in self.rows.items()})
        self.assertRaises(ValueError,r.compare_inputs,{k:v+v for k,v in self.rows.items()})
        self.assertRaises(ValueError,r.compare_inputs,{'tbd':self.rows['tbd']})

    def test_reject_tampered_receipt(self):
        for field in ('ticket','device','shared','query','wait','replay','tail','submit','inputs'):
            row = deepcopy(self.rows['tbd'][0])
            if field=='ticket':row['ticket']['index'] = 84
            if field=='device':row['hardware'] = 'a'*64
            if field=='shared':row['exclusive_at_end'] = False
            if field=='query':row['online']['query_ticks'][-1] -= 1
            if field=='wait':row['online']['clock']['full']['blocked_s'] = 0
            if field=='replay':row['physical']['end'] = 'f'*64
            if field=='tail':row['chunks']['used'][-1] = 12
            if field=='submit':row['chunks']['submitted'] = 'b'*64
            if field=='inputs':row['inputs'].pop()
            self.assertRaises(ValueError,r.check,'tbd',0,row)

    def test_closed_by_default_and_no_repeat(self):
        with TemporaryDirectory() as tmp, patch.object(r,'HERE',Path(tmp)):
            root = Path(tmp)/'runs'
            g = dict(group='pilot',device=r.DEVICE,plan=r.PLAN,audit=r.AUDIT,pilot=None)
            self.assertRaises(FileNotFoundError,r.authorize,root,'molmo',-1,r.pin(g))
            r.save(Path(tmp)/'grant-pilot.json',g)
            self.assertRaises(ValueError,r.authorize,root,'molmo',-1,'0'*64)
            self.assertEqual(r.authorize(root,'molmo',-1,r.pin(g)),r.ids(-1))
            (root/'molmo').mkdir(parents=True)
            self.assertRaises(ValueError,r.authorize,root,'molmo',-1,r.pin(g))
            self.assertRaises(FileNotFoundError,r.authorize,root,'tbd',0,r.pin(g))

    def test_before_reading_any_scene_or_policy(self):
        scene,rec,_ = r.branch('molmo',0)
        self.assertRaises(ValueError,r.handover,scene,rec,1,None,None)
        self.assertRaises(ValueError,r.episode,None,scene,rec)
        self.assertRaises(ValueError,r.episode,None,scene,rec,replay=np.zeros((559,7),np.float32))


if __name__=='__main__':
    unittest.main()
