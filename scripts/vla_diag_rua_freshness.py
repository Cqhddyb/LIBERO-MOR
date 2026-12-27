"""Sensor delivery contract. Obtain stamps from the trusted sensor, not the planner."""
from dataclasses import dataclass
from hashlib import sha256


@dataclass(frozen=True)
class Stamp:
    episode: str
    profile: str
    sensor: str
    tick: int
    digest: str

    @classmethod
    def capture(cls, episode, profile, sensor, tick, data):
        if not all(type(x) is str and x for x in (episode, profile, sensor)):
            raise ValueError('episode, observation profile and sensor required')
        if type(tick) is not int or tick < 0 or type(data) is not bytes or not data:
            raise ValueError('nonnegative physical tick and immutable sensor bytes required')
        return cls(episode, profile, sensor, tick, sha256(data).hexdigest())


def deliver(stamp, data, *, episode, profile, sensor, tick, planned_age=0):
    """Check exactly the registered lag, never just an upper bound on age.

    `profile` must identify the permission set and observation intervention.
    Only a trusted fault schedule may override the default of same-tick delivery.
    This validates metadata and bytes, not the honesty of a capture callback.
    """
    if type(tick) is not int or type(planned_age) is not int or not 0 <= planned_age <= tick:
        raise ValueError('invalid age or decision tick')
    if (type(stamp) is not Stamp or type(stamp.tick) is not int or
            stamp != Stamp.capture(episode, profile, sensor, tick-planned_age, data)):
        raise ValueError('wrong capture, timing or access profile')
    return data
