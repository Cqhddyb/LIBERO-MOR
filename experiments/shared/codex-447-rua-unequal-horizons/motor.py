"""Synthetic hook only. The artificial TCP coordinate encodes absolute time."""
import numpy as np


def block(obs, width):
    t = round(float(obs['robot0_eef_pos'][0])*1000)
    x = np.arange(7*t,7*(t+width)).reshape(width,7)
    return ((x%251-125)/128).astype(np.float32)


class Policy:
    def reset(self): pass
    def predict(self,obs): return block(obs,12)
