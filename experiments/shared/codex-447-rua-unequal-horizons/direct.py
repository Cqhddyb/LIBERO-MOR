from motor import block


class Policy:
    def reset(self): pass
    def predict(self,obs): return block(obs,10)
