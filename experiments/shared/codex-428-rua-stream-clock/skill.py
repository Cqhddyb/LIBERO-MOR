"""Echo the source frame from the shared proprioception. Not a robot policy."""
import numpy as np


class Policy:
    def reset(self):
        pass

    def predict(self, obs):
        tick = round(float(obs['robot0_eef_pos'][0])*1000)
        if obs['agentview_image'][0,0,2] != tick%256 or obs['robot0_eye_in_hand_image'][0,0,2] != (tick+101)%256:
            raise ValueError('images and state have different origins')
        block = np.zeros((20,7),np.float32)
        block[:,0] = (tick+1)/512
        block[:,6] = 0.625
        return block
