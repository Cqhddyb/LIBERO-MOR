"""Second isolated probe: different signed motion and a nonbinary gripper."""
import numpy as np


class Policy:
    def reset(self):
        pass

    def predict(self, obs):
        action = np.array([-.00125,.0025,-.00375,.0005,-.00075,.001,-.625],np.float32)
        return np.tile(action,(20,1))
