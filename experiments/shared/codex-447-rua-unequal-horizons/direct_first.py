from motor import block


class Policy:
    def reset(self):
        self.direct = False

    def predict(self,obs):
        self.direct = not self.direct
        return block(obs,10) if self.direct else None
