"""Compute the same proposal. The other process writes only the first 200 ticks."""
from direct import Policy as Direct


class Policy(Direct):
    def predict(self,obs):
        block = super().predict(obs)
        return None if self.index <= 200 else block
