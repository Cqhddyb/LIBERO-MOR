"""Request 14 separate grants, then resume the independently computed motion at tick 140."""
from direct478 import Policy as Direct


class Policy(Direct):
    def predict(self, obs):
        block = super().predict(obs)
        return None if self.t <= 140 else block
