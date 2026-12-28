"""One trusted capture for several fixed *publication* profiles in a single Atlas episode.

Use only if the raw sensor, display settings and intervention source are identical
for all consumers. The host authenticates callers and selects their profile. Never
expose this object or the callbacks to an agent. Use separate Frames instances for
profile-specific rendering. There is no inference, renderer or clock exemption here.
"""
from threading import Lock
from time import perf_counter_ns

if __package__:
    from .vla_diag_rua_hybrid import Frames
else:
    from vla_diag_rua_hybrid import Frames


class RoleFrames(Frames):
    """Drop-in `frames=` service for Hybrid / CommandWindow with eager fan-out.

    On first access to a camera in a tick, generate *all* authorized variants.
    `publish` must be a trusted, pure, deterministic operation. Its argument is
    a fresh copy and may be modified in place. Cache only published images,
    never the raw source. Account for eager publication even on unused profiles.
    A sensor or publication error invalidates this instance, not just one reader.
    """
    def __init__(self, capture, publish, *, version, permissions):
        if (type(permissions) is not dict or any(type(cs) not in (list, tuple, frozenset)
                                                 for cs in permissions.values())):
            raise ValueError('expected fixed profile to camera lists')
        super().__init__(capture, publish, version=version, permissions=permissions, cache=True)
        self._lock = Lock()
        self._failed = False
        self.published = 0

    def bind(self):
        if not self._lock.acquire(blocking=False):
            raise ValueError('concurrent camera bind')
        try:
            super().bind()
        finally:
            self._lock.release()

    def read(self, tick, camera, profile):
        if not self._lock.acquire(blocking=False):
            raise ValueError('concurrent or recursive camera request')
        try:
            if (self._failed or not self._bound or type(tick) is not int or tick < max(0, self._tick)):
                raise ValueError('unavailable camera service or stale frame')
            if (type(profile) is not str or type(camera) is not str or
                    camera not in self._allowed.get(profile, ())):
                raise ValueError('camera denied')
            start = perf_counter_ns()
            self.requests += 1
            try:
                if tick != self._tick:
                    self._values.clear()
                    self._tick = tick
                key = (self._version, profile, camera)
                if key in self._values:
                    self.hits += 1
                else:
                    self.captures += 1
                    raw = self._rgb(self._capture(camera))
                    staged = {}
                    for role, allowed in self._allowed.items():
                        if camera in allowed:
                            value = self._publish(tick, camera, role, raw.copy())
                            staged[self._version, role, camera] = self._rgb(value)
                    self._values.update(staged)
                    self.published += len(staged)
                return self._values[key].copy()
            except BaseException:
                self._failed = True
                self._values.clear()
                raise
            finally:
                self.wait_ns += perf_counter_ns() - start
        finally:
            self._lock.release()
