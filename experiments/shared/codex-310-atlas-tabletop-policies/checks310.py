"""Offline transport and host integration only. No robot or external policy is loaded."""
from contextlib import nullcontext
from copy import deepcopy
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace as Box
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parent))
import run310 as r
from checks245 import Inputs, Observer, Synthetic


def sample(name,i,stale=False):
    scene,task,tag = r.branch(name,i)
    env = Inputs()
    worker = Synthetic(r.BLOCKS[name],task['instruction'])
    digest = r.sha(r.wire(r.packet(env.obs,task,worker.spec),worker.spec))
    first = dict(reset=r.locked()['rows'][i]['expected'],before=digest,after='0'*64 if stale else digest)
    def codes(env,rec,s):
        return [3 if env._check_success() and k in task['goal'].split('-') else 0 for k in r.sim.ATOMS]
    with patch.object(r.control,'Recorder',Observer),patch.object(r.sim,'atom_codes',codes),\
            patch.object(r.sim,'check_sim_healthy',lambda _:None):
        tape,x,states,online = r.episode(env,scene,task,client=worker,first=first)
        again,y,history,none = r.episode(Inputs(),scene,task,replay=tape)
    if not (tape.tobytes()==again.tobytes() and x==y and states==history and none is None and
            worker.calls==559//worker.h+1):
        raise ValueError('inconsistent path')
    return dict(ticket=tag,physical=x,hardware=r.DEVICE,exclusive_at_end=True,replay=r.pin(y),**online[-1])


class Runner(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = {m:[sample(m,i) for i in range(2)] for m in r.BLOCKS}

    def test_registry(self):
        for i in range(328):
            for m in r.BLOCKS:
                scene,t,tag = r.branch(m,i)
                self.assertEqual(tag['request'],t['request_id'])
                self.assertIn(scene.arena,r.geometry.WORLD)
        self.assertEqual(r.audit.paired('first',self.rows)['calls'],dict(molmo=112,tbd=94))
        self.assertRaises(ValueError,r.audit.paired,'pilot_tail',self.rows)

    def test_cache(self):
        scene,task,_ = r.branch('tbd',0)
        env = Inputs()
        env.sim = Box(model=Box(_model=Box(vis=Box(quality=Box(offsamples=0)))))
        spec = Synthetic(12,task['instruction']).spec
        views = {k.removesuffix('_image'):r.sha(env.obs[k].tobytes()) for k in (r.EXT,r.WRIST)}
        initial = dict(rgb=views,end=r.sha(r.np.asarray(env.get_sim_state(),dtype='<f8').tobytes()))
        with patch.object(r.native.admission,'pictures',return_value=views):
            first = r.initial(env,task,spec,initial)
            self.assertEqual(first['before'],first['after'])
            env.obs[r.EXT][0,0,0] = 1
            self.assertRaises(ValueError,r.initial,env,task,spec,initial)
        self.assertRaisesRegex(ValueError,'stale first packet',sample,'molmo',0,True)

    def test_transport(self):
        row = self.rows['tbd'][0]
        self.assertEqual(row['chunks']['used'][-1],8)
        f = r.check('tbd',0,row)
        self.assertTrue(f['lost'] and not f['strict20'])
        self.assertEqual(f['first_strict'],530)
        for bad in [dict(row,initial={}),dict(row,chunks=dict(row['chunks'],used=[12]*47)),
                    dict(row,exclusive_at_end=False),dict(row,inputs=row['inputs'][1:]),dict(row,replay='1'*64)]:
            self.assertRaises(ValueError,r.check,'tbd',0,bad)
        altered = deepcopy(self.rows)
        altered['tbd'][0]['inputs'][0] = '0'*64
        altered['tbd'][0]['initial'].update(before='0'*64,after='0'*64)
        self.assertRaisesRegex(ValueError,'across policies',r.audit.paired,'first',altered)

    def test_issue_once(self):
        for m in r.BLOCKS:
            port = r.native.gate if m=='molmo' else r.native.second
            data = deepcopy(r.locked())
            profile = data['profiles'][m]
            synthetic = {'test':m}
            profile['profile'] = r.pin(synthetic)
            client = Box(spec={'native_replan_horizon':profile['horizon']})
            issued = []
            def issue(folder,model,i,c,egl,gpu):
                self.assertEqual((model,c,egl,gpu),(m,client,9,7))
                issued.append(i)
                return self.rows[model][i]
            with TemporaryDirectory() as tmp, patch.object(r,'HERE',Path(tmp)),\
                    patch.object(r,'locked',return_value=data),patch.object(r.native,'hardware',return_value=r.DEVICE),\
                    patch.object(r.native.g,'configure',return_value=r.native.g.prior()['stack']),\
                    patch.object(r.native.g.p,'verify_assets',return_value=r.native.first.ASSETS),\
                    patch.object(r,'exclusive_device',return_value=nullcontext(9)),\
                    patch.object(r.sim,'policy_worker',return_value=nullcontext(client)),\
                    patch.object(port,'profile',return_value=synthetic),patch.object(r,'issue',issue),patch('builtins.print'):
                root = Path(tmp)/'trial'
                permit = r.assignment(m)
                r.save(Path(tmp)/f'grant-first-{m}.json',permit)
                self.assertRaises(ValueError,r.authorize,root,m,'0'*64)
                args = Box(run=root,policy=m,gpu=7,worker_python='none',dependencies='none',release=r.pin(permit))
                r.run(args)
                self.assertEqual(issued,[0,1])
                self.assertEqual(r.read(root/m/'complete.json'),r.pin(self.rows[m]))
                args.run = Path(tmp)/'other'
                self.assertRaisesRegex(ValueError,'spent',r.run,args)


if __name__=='__main__':
    unittest.main()
