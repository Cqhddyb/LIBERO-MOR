"""Artificial delegated actuator. Both workers encode the same physical packet."""
from upper import reply


class Policy:
    def reset(self):
        pass

    def predict(self, obs):
        return reply(obs, b'skill')
