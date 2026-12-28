"""Route concurrent tool-agent answers on a trusted host (Python standard library).

Keep the callback ticket and Question beside the submitted future, never inside
an agent prompt or an agent-controlled response. This is an in-memory mailbox,
not permission to issue commands, a persistent reservation or a retry service.
"""
from __future__ import annotations

from dataclasses import dataclass
import re
from threading import Lock
from time import monotonic_ns


def _check(ok, message):
    if not ok:
        raise ValueError(message)


def _label(x):
    return type(x) is str and x.strip()==x and 0<len(x)<=256


@dataclass(frozen=True)
class Question:
    """Host binding. episode must change on reset; packet covers all authorized inputs."""
    slot: str
    episode: str
    tick: int
    stage: str
    packet: str
    menu: tuple[str,...]
    deadline_ns: int | None

    def __post_init__(self):
        _check(all(_label(v) for v in (self.slot,self.episode,self.stage)) and
               type(self.tick) is int and self.tick>=0, 'invalid destination or decision tick')
        _check(type(self.packet) is str and re.fullmatch('[0-9a-f]{64}',self.packet), 'invalid packet digest')
        _check(type(self.menu) is tuple and self.menu and all(map(_label,self.menu)) and
               len(set(self.menu))==len(self.menu), 'expected an immutable choice menu')
        _check(self.deadline_ns is None or type(self.deadline_ns) is int and self.deadline_ns>0,
               'expected an absolute deadline in host nanoseconds')


@dataclass(frozen=True)
class Delivery:
    question: Question
    status: str
    answer: str | None


class ReplyBatch:
    """One outstanding question per active robot slot. No synchronization barrier.

    Supply the existing absolute episode deadlines (not a new budget). For an
    offline routing test only, set replay=True with no deadlines. Nothing here
    reads sensors, sends requests, executes actions or determines a verdict.
    """
    def __init__(self, questions, *, clock=monotonic_ns, replay=False):
        plan = tuple(questions)
        _check(type(replay) is bool and callable(clock) and plan and
               all(type(q) is Question and (q.deadline_ns is None)==replay for q in plan),
               'mixed or missing deadlines')
        _check(len({q.slot for q in plan})==len({q.episode for q in plan})==len(plan),
               'duplicate slot or episode')
        self._pending = {object():q for q in plan}
        self._tickets = tuple(self._pending)
        self._received = {}
        self._lock = Lock()
        self._clock = None if replay else clock
        self._last = 0
        self._broken = False
        if not replay:
            now = self._now()
            _check(all(now<q.deadline_ns for q in plan),'already out of time')

    @property
    def tickets(self):
        """Opaque per-submission objects, in issue order. Do not serialize them."""
        return self._tickets

    def _now(self):
        _check(not self._broken,'host clock failed; batch closed')
        if self._clock is None:
            return None
        try:
            now = self._clock()
            _check(type(now) is int and now>=self._last,'host clock moved backwards or is invalid')
            self._last = now
            return now
        except BaseException:
            self._broken = True
            raise

    def _late(self,ticket,binding):
        _check(type(ticket) is object and type(binding) is Question and self._pending.get(ticket)==binding,
               'wrong batch, stale binding or already consumed')
        now = self._now()
        return now is not None and now>=binding.deadline_ns

    def receive(self,ticket,*,sent,answer):
        """Use only the host callback's original ticket and sent Question. No second answer."""
        with self._lock:
            late = self._late(ticket,sent)
            _check(ticket not in self._received, 'duplicate reply')
            valid = type(answer) is str and answer in sent.menu
            status = 'late' if late else ('accepted' if valid else 'invalid')
            self._received[ticket] = Delivery(sent,status,answer if status=='accepted' else None)

    def take(self,ticket,*,current,close=False):
        """Consume once against the slot's live binding. LookupError means still waiting.

        close=True ends collection early for this question only. A response that
        arrived in time but waited past the deadline is never released for use.
        """
        with self._lock:
            _check(type(close) is bool,'close must be explicit')
            late = self._late(ticket,current)
            result = self._received.get(ticket)
            if result is None:
                if not (close or late):
                    raise LookupError('reply pending; do not resubmit')
                result = Delivery(current,'missing',None)
            elif late and result.status=='accepted':
                result = Delivery(current,'late',None)
            self._received.pop(ticket,None)
            del self._pending[ticket]
            return result
