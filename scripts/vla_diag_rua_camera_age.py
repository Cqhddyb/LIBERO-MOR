"""Single-host camera guard: cache one tick, not the last image from each camera.

Only the trusted capture path supplies stamps. The policy receives plain bytes.
No simulator, inference or clock advancement is performed by this module.
"""
from dataclasses import dataclass
from hashlib import sha256


def _check(condition, reason):
    if not condition:
        raise ValueError(reason)


@dataclass(frozen=True)
class Stamp:
    episode: str
    camera: str
    tick: int

    def __post_init__(self):
        _check(all(type(s) is str and s.strip() for s in (self.episode, self.camera))
               and type(self.tick) is int and self.tick >= 0, 'invalid capture identity')


@dataclass(frozen=True)
class Frame:
    stamp: Stamp
    pixels: bytes

    def __post_init__(self):
        _check(type(self.stamp) is Stamp and type(self.pixels) is bytes and self.pixels,
               'expected a stamped immutable image')

    @property
    def digest(self):
        return sha256(self.pixels).hexdigest()


def require(expected, actual, digest, reference):
    """Call before delivery, with the independent capture log's content commitment."""
    _check(type(expected) is Stamp and type(actual) is Stamp, 'missing stamp')
    _check(expected.episode == actual.episode, 'wrong episode')
    _check(expected.camera == actual.camera, 'wrong camera')
    _check(expected.tick == actual.tick, 'wrong tick')
    _check(type(digest) is str and len(digest) == 64 and all(c in '0123456789abcdef' for c in digest)
           and type(reference) is str and digest == reference, 'wrong image')


class TickCache:
    """Use one per episode on the simulation thread. Readers may retain old references.

    The producer must supply its *acquisition* stamp, not echo the request stamp.
    A failed read invalidates that tick rather than silently retrying or falling back.
    """
    def __init__(self, episode):
        _check(type(episode) is str and episode.strip(), 'bad episode')
        self.episode = episode
        self.tick = -1
        self.reads = self.hits = 0
        self._frames = {}

    def get(self, camera, tick, capture):
        expected = Stamp(self.episode, camera, tick)
        _check(tick >= self.tick, 'clock went backwards')
        if tick != self.tick:
            self.tick = tick
            self._frames.clear()
        if camera not in self._frames:
            self._frames[camera] = None
            self.reads += 1
            result = capture(camera)
            _check(type(result) is Frame and result.stamp == expected, 'capture stamp mismatch')
            self._frames[camera] = result
        else:
            _check(self._frames[camera] is not None, 'failed acquisition')
            self.hits += 1
        return self._frames[camera]
