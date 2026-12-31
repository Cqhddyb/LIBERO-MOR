"""Skill proposal fault. Preserve all four non-translational coordinates bit for bit."""
from direct import Policy as Motor


class Policy(Motor):
    def predict(self, obs):
        action = super().predict(obs)
        if self.index in (140, 160):
            action[:, :3] = 0
        return action
