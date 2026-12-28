"""Assemble one authorized, co-timed RUA input from a bounded batch, never by arrival position.

This is a trusted host operation, not a clock or a sensor. Mask bytes and stamp
at capture. End collection at the original cutoff; never wait or grant time here.
"""
from dataclasses import dataclass
import re

if __package__:
    from .vla_diag_rua_freshness import Stamp, deliver
else:
    from vla_diag_rua_freshness import Stamp, deliver


def require(ok,why):
    if not ok:
        raise ValueError(why)


@dataclass(frozen=True)
class Selection:
    # Evidence for the host. Missing means there is no publishable packet, not an all-zero tensor.
    missing: tuple[str,...]
    stamps: tuple[Stamp,...] | None


@dataclass(frozen=True)
class Snapshot:
    """One episode, access/intervention profile and decision tick. Freeze before receiving events.

    Each row of `schedules` specifies one age per channel in canonical order.
    Default: require all channels at the current tick. Multiple rows are for
    paired host-side controls, never for choosing a fallback after seeing data.
    """
    episode: str
    profile: str
    tick: int
    channels: tuple[str,...]
    allowed_ages: tuple[int,...] = (0,)
    schedules: tuple[tuple[int,...],...] = ()

    def __post_init__(self):
        require(type(self.channels) is tuple and self.channels and
                all(type(s) is str and s for s in (self.episode,self.profile,*self.channels)) and
                len(set(self.channels))==len(self.channels),'explicit, unique channels and profile required')
        require(type(self.tick) is int and self.tick>=0 and type(self.allowed_ages) is tuple and
                all(type(a) is int and 0<=a<=self.tick for a in self.allowed_ages) and
                len(self.allowed_ages)==len(set(self.allowed_ages)),'invalid capture window')
        require(type(self.schedules) is tuple,'immutable schedule required')
        if not self.schedules:
            object.__setattr__(self,'schedules',((0,)*len(self.channels),))
        require(all(type(row) is tuple and len(row)==len(self.channels) and
                    all(type(age) is int and age in self.allowed_ages for age in row) for row in self.schedules)
                and len(self.schedules)==len(set(self.schedules)),'invalid or duplicated age schedule')

    def _index(self,stamps):
        slots = {}
        for s in stamps:
            require(type(s) is Stamp and (s.episode,s.profile)==(self.episode,self.profile) and
                    type(s.sensor) is str and s.sensor in self.channels and type(s.tick) is int and
                    self.tick-s.tick in self.allowed_ages and type(s.digest) is str and
                    re.fullmatch('[0-9a-f]{64}',s.digest),'wrong episode, profile, channel, tick or digest')
            key = s.sensor,s.tick
            require(slots.setdefault(key,s)==s,'conflicting captures for one sensor tick')
        return slots

    def select(self,stamps):
        """Recount metadata only. This cannot validate or release any sensor bytes."""
        slots = self._index(stamps)
        selections = []
        for ages in self.schedules:
            keys = [(s,self.tick-age) for s,age in zip(self.channels,ages,strict=True)]
            missing = tuple(s for s,t in keys if (s,t) not in slots)
            selections.append(Selection(missing,None if missing else tuple(slots[k] for k in keys)))
        return tuple(selections)

    def assemble(self,packets):
        """Return (host receipt, ordered bytes or None) per schedule. Check even unused/duplicate bytes."""
        rows = tuple(packets)
        selections = self.select(s for s,_ in rows)
        data = {}
        for s,value in rows:
            checked = deliver(s,value,episode=self.episode,profile=self.profile,sensor=s.sensor,
                              tick=self.tick,planned_age=self.tick-s.tick)
            require(data.setdefault(s,checked)==checked,'different content under an existing stamp')
        return tuple((sel,None if sel.missing else tuple(data[s] for s in sel.stamps)) for sel in selections)
