"""Force the same ten grants and four direct blocks under both motor representations."""
from motor420 import Policy as Motor


class Policy(Motor):
    def predict(self,obs):
        block = super().predict(obs)
        return None if self.t <= 200 else block
