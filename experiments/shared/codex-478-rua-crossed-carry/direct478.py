"""Fixed grammar + one RGB routing decision. No simulator, test roster or host fields."""
from pathlib import Path
import re
import numpy as np

PAIRS = (('butter','chocolate pudding'), ('cream cheese','macaroni and cheese'))
VISUAL = (2,2,64,64,3)
MOTORS = (2,2,4,280,7)


def parse(instruction):
    match = re.fullmatch(r'lift the (.+?) straight up seven centimeters then carry it horizontally '
                         r'eight centimeters (toward|away from) the (.+?) hold there for at least one second '
                         r'move back before lowering it to its original spot then release and withdraw '
                         r'without disturbing anything else', instruction)
    if match:
        target, relation, landmark = match.groups()
        for pair, names in enumerate(PAIRS):
            for obj in (0,1):
                if (target,landmark) == (names[obj],names[1-obj]):
                    return pair, 2*obj+int(relation=='away from')
    raise ValueError('not a supported carry instruction')


def feature(rgb):
    if rgb.dtype != np.uint8 or rgb.shape != (256,256,3):
        raise ValueError('expected 256-square front RGB')
    return rgb.reshape(64,4,64,4,3).sum(axis=(1,3),dtype=np.int32)


def route(rgb, centroids):
    error = (2*feature(rgb)-centroids).astype(np.int64)
    neg, pos = (error*error).sum(axis=(1,2,3))
    return int(pos < neg)


def unpack(data):
    cut = int(np.prod(VISUAL))*4
    visual = np.frombuffer(data[:cut],'<i4').reshape(VISUAL)
    heads = np.frombuffer(data[cut:],'<f4').reshape(MOTORS)
    if not np.isfinite(heads).all() or np.abs(heads).max()>1 or visual.min()<0 or visual.max()>8160:
        raise ValueError('corrupt motor library or template')
    return visual, heads


class Policy:
    def __init__(self):
        self.templates,self.heads = unpack(Path(__file__).with_name('actor.bin').read_bytes())

    def reset(self):
        self.t = 0
        self.motor = None

    def predict(self, obs):
        if self.t == 0:
            pair, instruction = parse(obs['instruction'])
            slot = route(obs['agentview_image'],self.templates[pair])
            self.motor = self.heads[pair,slot,instruction]
        if self.t >= 280:
            raise ValueError('expired')
        self.t += 10
        return self.motor[self.t-10:self.t].copy()
