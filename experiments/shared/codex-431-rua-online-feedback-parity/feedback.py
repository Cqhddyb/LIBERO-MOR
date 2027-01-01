"""Feedback on the two fresh public observations; no wall time, tick ID or fault flag."""
from direct import Policy as Motor


class Policy(Motor):
    def reset(self):
        super().reset()
        self.retry = False

    def predict(self, obs):
        t = self.index
        original = super().predict(obs)
        if t == 120:
            self.before = float(obs['robot0_eef_pos'][0])
        if t == 160:
            dx = float(obs['robot0_eef_pos'][0]) - self.before
            self.retry = abs(round(dx*1_000_000)) < 10_000
        if self.retry:
            return self.proposal[t-40:t-20].copy()
        return original
