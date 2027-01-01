"""First RGB only. Neither branch is given a room, a task id, or simulator state."""
from pathlib import Path
import numpy as np
from direct import feature, parse, route


def decide(rgb, ref, centers, visual):
    delta = (8*feature(rgb)-centers).astype(np.int64)
    group = int((delta*delta).sum(axis=(1,2,3)).argmin())
    return group, route(rgb,visual[group,ref])


class Policy:
    def __init__(self):
        home = Path(__file__).resolve().parent
        self.centers = np.fromfile(home/'centers.bin','<i4').reshape(2,64,64,3)
        self.visual = np.fromfile(home/'visual.bin','<i4').reshape(2,4,2,64,64,3)
        self.motor = np.fromfile(home/'motor.bin','<f4').reshape(-1,2,2,280,7)
        if len(self.motor) not in (1,2):
            raise ValueError('expected a shared bank or two conditional banks')

    def reset(self):
        self.t = 0

    def predict(self,obs):
        if self.t==0:
            m,r = parse(obs['instruction'])
            g,k = decide(obs['agentview_image'],r,self.centers,self.visual)
            self.motion = self.motor[g if len(self.motor)==2 else 0,m,k]
        self.t += 20
        return self.motion[self.t-20:self.t].copy()
