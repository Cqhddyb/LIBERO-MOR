"""Same decision; delegate only the original prefix."""
from feedback import Policy as Feedback


class Policy(Feedback):
    def predict(self, obs):
        proposal = super().predict(obs)
        return None if self.index <= 200 and not self.retry else proposal
