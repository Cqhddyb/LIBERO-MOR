"""One trusted adapter per robot. Never join the whole wave before sending a reply.

Callbacks run on independent threads. Bound each I/O operation at the adapter:
Python cannot safely interrupt an in-flight write. The host, not a policy, owns
these callbacks and checks its action deadline again at the receiving simulator.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from threading import Lock
from time import monotonic_ns
from typing import Callable

if __package__:
    from .vla_diag_rua_replies import Question, ReplyBatch
else:
    from vla_diag_rua_replies import Question, ReplyBatch


@dataclass(frozen=True)
class Endpoint:
    """receive obtains a live binding. query sends only its authorized public input."""
    slot: str
    episode: str
    receive: Callable[[], Question]
    query: Callable[[], str]
    current: Callable[[], Question]
    deliver: Callable[[Question, str], None]


@dataclass(frozen=True)
class Receipt:
    question: Question
    status: str
    ready: int
    submitted: int | None = None
    returned: int | None = None
    sent: int | None = None


def _check(condition, message):
    if not condition:
        raise ValueError(message)


class ReadyWave:
    """Single-use wave. A completed send is not evidence of action execution.

    A peer's failure cannot undo concurrent sends. If a callback raises, check
    the affected receiver's independent status. Never retry the wave or assume
    that the other slots did not receive or execute their answers.
    """
    def __init__(self, endpoints, *, clock=monotonic_ns):
        jobs = tuple(endpoints)
        _check(callable(clock) and jobs and all(type(j) is Endpoint and
               all(type(s) is str and s and s == s.strip() for s in (j.slot,j.episode)) and
               all(callable(f) for f in (j.receive,j.query,j.current,j.deliver)) for j in jobs),
               'expected trusted slot callbacks')
        _check(len({j.slot for j in jobs}) == len({j.episode for j in jobs}) == len(jobs),
               'duplicate slot or reset identity')
        self._jobs = jobs
        self._guard = Lock()
        self._used = False
        self._clock = clock

    def _serve(self, endpoint):
        last = 0

        def now():
            nonlocal last
            t = self._clock()
            _check(type(t) is int and t >= last, 'invalid or decreasing host clock')
            last = t
            return t

        q = endpoint.receive()
        ready = now()
        _check(type(q) is Question and (q.slot,q.episode) == (endpoint.slot,endpoint.episode)
               and q.deadline_ns is not None, 'wrong or untimed hand-back')
        if ready >= q.deadline_ns:
            return Receipt(q,'late',ready)
        mailbox = ReplyBatch((q,), clock=now)
        ticket, = mailbox.tickets
        _check(endpoint.current() == q, 'reset before query')
        submitted = now()
        if submitted >= q.deadline_ns:
            return Receipt(q,'late',ready)
        answer = endpoint.query()
        returned = now()
        mailbox.receive(ticket,sent=q,answer=answer)
        result = mailbox.take(ticket,current=endpoint.current())
        if result.status != 'accepted':
            return Receipt(q,result.status,ready,submitted,returned)
        sent = now()
        if sent >= q.deadline_ns:
            return Receipt(q,'late',ready,submitted,returned)
        endpoint.deliver(result.question,result.answer)
        return Receipt(q,'sent',ready,submitted,returned,sent)

    def run(self):
        """Dispatch inside each lane, then return receipts in original slot order."""
        with self._guard:
            _check(not self._used, 'already issued or uncertain; do not retry')
            self._used = True
        with ThreadPoolExecutor(max_workers=len(self._jobs)) as pool:
            jobs = [pool.submit(self._serve,j) for j in self._jobs]
            return tuple(f.result() for f in jobs)
