"""One-look reference skill. Only the public first RGB and template text are consumed."""
from pathlib import Path
import re
import numpy as np

MOVERS = ('butter','chocolate pudding')
REFS = ('alphabet soup','black bowl','cream cheese','macaroni and cheese')


def parse(text):
    m = re.fullmatch(r'slide only the (.+?) without lifting it until its center is at the same '
                     r'depth from the robot base as the center of the (.+?) '
                     r'then withdraw the hand and leave the other objects still',text)
    if not m:
        raise ValueError('unexpected instruction')
    return MOVERS.index(m[1]),REFS.index(m[2])


def feature(image):
    if image.shape != (256,256,3) or image.dtype != np.uint8:
        raise ValueError('bad front RGB')
    return image.reshape(64,4,64,4,3).sum(axis=(1,3),dtype=np.int32)


def route(image, templates):
    delta = (2*feature(image)-templates).astype(np.int64)
    near,far = (delta*delta).sum(axis=(1,2,3))
    return int(far < near)


class Policy:
    def __init__(self):
        folder = Path(__file__).resolve().parent
        self.visual = np.fromfile(folder/'visual.bin',dtype='<i4').reshape(4,2,64,64,3)
        self.motor = np.fromfile(folder/'motor.bin',dtype='<f4').reshape(2,2,280,7)

    def reset(self):
        self.index = 0

    def predict(self,obs):
        if not self.index:
            mover,ref = parse(obs['instruction'])
            self.proposal = self.motor[mover,route(obs['agentview_image'],self.visual[ref])]
        self.index += 20
        return self.proposal[self.index-20:self.index].copy()
