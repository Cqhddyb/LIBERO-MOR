"""Two simulated worker futures completing in reverse order. Wiring only; no network or robot."""
from concurrent.futures import Future
from functools import partial
from hashlib import sha256
from pathlib import Path
import sys
from time import monotonic_ns

sys.path.insert(0,str(Path(__file__).resolve().parents[3]/'scripts'))
from vla_diag_rua_replies import Question, ReplyBatch


def callback(host,ticket,sent,future):
    # Store these identifiers with the future at submission; do not ask the worker for them.
    if future.cancelled() or future.exception() is not None:
        return  # Leave unavailable; close the collection, never resubmit this request.
    host.receive(ticket,sent=sent,answer=future.result())


def example():
    # A real evaluator must take these absolute cutoffs from the original episode clocks.
    cutoff = monotonic_ns()+10_000_000_000
    inputs = (b'public packet for first return',b'public packet for second return')
    plan = [Question(str(i),f'episode-{i}',240,'release',sha256(data).hexdigest(),('RETRY','RETRACT'),cutoff)
            for i,data in enumerate(inputs)]
    host = ReplyBatch(plan)
    sends = [Future(),Future()]
    for pending,ticket,sent in zip(sends,host.tickets,plan,strict=True):
        pending.add_done_callback(partial(callback,host,ticket,sent))
    # As each reply arrives, recheck the destination against *current* trusted slot state.
    visible = {}
    for i,answer in [(1,'RETRY'),(0,'RETRACT')]:
        sends[i].set_result(answer)
        result = host.take(host.tickets[i],current=plan[i])
        if result.status!='accepted':
            raise RuntimeError('no action to submit')
        visible[result.question.episode] = result.answer
    return visible


if __name__=='__main__':
    print(example())
