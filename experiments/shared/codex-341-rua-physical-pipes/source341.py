"""Local trusted MuJoCo source for the equal-access single-read host. No actor imports."""
from hashlib import sha256
from pathlib import Path
import math
import sys

import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parent.parent/'codex-333-rua-open-control'))
import one_read333 as one
import reset333 as reset
from reset333 import pin, require
from one_read333 import oc


def elapsed_tick(t0, now):
    delta = (now-t0)*20
    require(math.isfinite(delta) and 0<=delta<=oc.TICKS+1e-6 and abs(delta-round(delta))<1e-6,
            'physical time off the 20 Hz grid')
    return round(delta)


class Source:
    """A fresh instance at each handover. The caller owns renderer and simulator lifetime."""
    def __init__(self, episode, env, renderer, initial, sim, trial):
        self.episode, self.env, self.renderer = episode, env, renderer
        self.sim, self.trial = sim, trial
        self.raw = {k:initial[k] for k in oc.INPUTS[2:]}
        self.rec = sim.TransferRecorder(env,trial.scene_id,trial.goal,oc.TICKS)
        self.states, self.positions, self.window, self.rendered = [], [], [], []
        self.t0 = float(env.sim.data._data.time)
        self.front = None
        require(not env.env.use_camera_obs, 'implicit capture')

    def position(self):
        tick = elapsed_tick(self.t0,float(self.env.sim.data._data.time))
        require(tick==len(self.states), 'simulator did not step exactly once')
        return one.Stamp(self.episode,tick,reset.state_digest(self.env))

    def proprio(self):
        return {k:self.raw[k] for k in oc.INPUTS[2:]}

    def capture(self):
        views = []
        for camera,name in zip(one.VIEWS,reset.VIEWS,strict=True):
            stamp = self.position()
            require(stamp.tick==len(self.rendered)//2*oc.CHUNK and stamp.tick<oc.TICKS, 'extra or early frame')
            self.renderer.update_scene(self.env.sim.data._data,camera=name)
            pixels = self.renderer.render().copy()
            require(self.position()==stamp and pixels.shape==oc.SHAPE and pixels.dtype==np.uint8
                    and pixels.std()>1, 'bad image or movement')
            views.append(one.Image(camera,stamp,pixels))
            self.rendered.append((stamp.tick,camera,sha256(pixels.tobytes()).hexdigest()))
        require(self.rendered[-1][2]!=self.rendered[-2][2], 'duplicate camera')
        if self.front is None:
            self.front = views[0].pixels.tobytes()
        return tuple(views)

    def step(self,command):
        self.raw,_,_,_ = self.env.env.step(command)
        self.sim.check_sim_healthy(self.env)
        require(not any(k in self.raw for k in oc.INPUTS[:2]), 'implicit camera in step')
        self.states.append(reset.state_digest(self.env))
        self.positions.append(self.raw['robot0_eef_pos'].tolist())
        if len(self.states)>oc.TICKS-10:
            self.window.append(self.sim.atom_codes(self.env,self.rec,self.trial.scene))
        self.rec.tick(float(command[-1]))

    def finish(self, tape, record):
        require(self.position().tick==oc.TICKS and self.states==record['states'][1:] and
                self.rendered==[(r['tick'],v['camera'],v['rgb']) for r in record['reads'] for v in r['images']],
                'acquisition history differs')
        process = self.rec.finish()
        process.pop('clock')
        target = self.sim.bank.inst(self.trial.scene.assignments(self.trial.goal)[0][0])
        poses = self.rec.poses[target]
        before = dict(touched=any(target in names for names in self.rec.robot_touch[:10]),
                      grasped=any(t<=10 for t in process['stable_grips'][target]),
                      lifted_30mm=bool(max(row[2]-poses[0][2] for row in poses[1:11])>=.03))
        return dict(process=process,endpoint=self.sim.terminal_readout(self.window,None),pretrigger=before,
                    commands_sha256=sha256(tape.astype('<f4').tobytes()).hexdigest(),
                    states_sha256=pin(self.states),end=self.states[-1],actuation=None)
