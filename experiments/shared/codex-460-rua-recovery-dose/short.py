"""Single-block take-back. Same fitted motor, no knowledge of the condition or outcome."""
from direct import Policy as Motor


class Policy(Motor):
    def predict(self, obs):
        at = self.index
        super().predict(obs)
        if at < 160:
            return None
        return self.proposal[at-20:at].copy()
