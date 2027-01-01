"""Apply the 406 translation fault after the common feedback controller."""
from feedback import Policy as Feedback


class Policy(Feedback):
    def predict(self, obs):
        proposal = super().predict(obs)
        if self.index in (140, 160):
            proposal[:, :3] = 0
        return proposal
