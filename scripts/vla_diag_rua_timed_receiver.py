"""Loaded RUA host preflight: absolute deadlines, bounded grants, and a terminal failure witness."""
from concurrent.futures import Future, ThreadPoolExecutor, wait
from pathlib import Path
from queue import SimpleQueue
from threading import Event
from time import perf_counter_ns as clock, sleep
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from vla_diag_rua_tick_audit import N, STEP, LIMIT, VERSION, audit, need, sha, integer


class Miss(RuntimeError):
    def __init__(self, receipt):
        self.receipt = receipt
        super().__init__(f"{receipt['kind']} on tick {receipt['tick']}; do not retry")


def validate_miss(r):
    """A callback failure is not proof of either execution or non-execution."""
    need(set(r)=={'kind','tick','due','observed','write','confirmed','writer','prior_writes','prior_confirmed'} and
         integer(r['tick']) and 1<=r['tick']<=N and r['due']==r['tick']*STEP and integer(r['observed']) and
         r['writer'] in ('direct','skill','hold'), 'invalid failure identity')
    need(len(r['prior_writes'])==len(r['prior_confirmed'])==r['tick']-1 and
         all(integer(a) and integer(b) and i*STEP<=a<b<(i+1)*STEP for i,(a,b) in
             enumerate(zip(r['prior_writes'],r['prior_confirmed']),1)), 'bad confirmed prefix')
    due,w,c = r['due'],r['write'],r['confirmed']
    now = r['observed']
    if r['kind']=='not_written':
        need(w is c is None and now>=due+STEP,'wrong missed write')
    elif r['kind']=='unknown':
        need(integer(w) and due<=w<due+STEP and w<=now and c is None,'wrong unknown delivery')
    else:
        need(r['kind']=='confirmed_late' and integer(w) and integer(c) and due<=w<due+STEP<=c==now,
             'wrong late confirmation')
    return dict(kind=r['kind'],tick=r['tick'],qualified_prefix=r['tick']-1,
                write_lag_ns=None if w is None else w-due, service_ns=None if c is None else c-w,
                observed_from_due_ns=now-due,qualified=False)


class Plain:
    def until(self,due,pending=None):
        if pending is not None:
            while not pending.done() and (left:=due-clock())>0:
                wait([pending],timeout=left/1e9)
            return pending.done() and clock()<=due
        while (left:=due-clock())>0:
            sleep(left/1e9)
        return False


class Receiver:
    """Owned entirely by the physics thread. A missed write closes even the unissued tail."""
    def __init__(self,waiter,initial,advance,stop,now=clock):
        self.waiter, self.raw, self.advance, self.stop, self.now = waiter,initial,advance,stop,now
        self.writes,self.done,self.samples = [],[],[]
        self.writer = None
        self.origin = now()

    def receive(self,cmd):
        i = len(self.done)+1
        need(not self.stop.is_set() and i<=N and self.writer in ('direct','skill','hold'), 'closed receiver')
        due = i*STEP
        data = cmd.astype('<f4',copy=False).tobytes()
        need(len(data)==28, 'bad command')
        self.waiter.until(self.origin+due)
        w = self.now()-self.origin

        def close(kind,observed,write=None,confirmed=None):
            self.stop.set()
            receipt = dict(kind=kind,writer=self.writer,tick=i,due=due,observed=observed,write=write,
                           confirmed=confirmed,prior_writes=self.writes.copy(),prior_confirmed=self.done.copy())
            validate_miss(receipt)
            raise Miss(receipt)

        need(w>=due,'premature timer')
        if w>=due+STEP:
            close('not_written',w)
        try:
            self.raw = self.advance(cmd.copy())
        except Exception:
            close('unknown',self.now()-self.origin,w)
        c = self.now()-self.origin
        if c>=due+STEP:
            close('confirmed_late',c,w,c)
        need(c>w, 'non-monotonic physics clock')
        self.samples.append(data)
        self.writes.append(w)
        self.done.append(c)
        return self.raw

    def send(self,host,writer,data):
        import numpy as np
        self.writer = writer
        start, n = host.tick,len(data)//28
        ticket = host.issue('direct' if writer=='hold' else writer,n,frame=start)
        receipt = host.submit(ticket,np.frombuffer(data,'<f4').reshape(n,7).tolist())
        need(receipt['status']=='completed' and not receipt['wall_reached'] and receipt['executed']==n and
             host.status(ticket)==receipt and host.tick==start+n==len(self.done) and
             b''.join(self.samples[start:])==data,'altered payload, lost lease or uncertain device')
        self.writer = None


def _loop(waiter,initial,text,advance,freeze,queue,stop,h):
    try:
        import numpy as np
        from vla_diag_rua_physical_clock import CommandWindow, INPUTS, START_GRIP, slot
        sink = Receiver(waiter,initial,advance,stop)
        host = CommandWindow(text,initial,sink.receive,budget=N,wall_ns=LIMIT,clock=clock)
        origin = sink.origin
        rows,packets,blocks = [],[],[]
        while host.tick<N:
            frame = host.tick
            row = dict(frame=frame,snapshot=clock()-origin)
            need(row['snapshot']<(frame+1)*STEP,'host missed snapshot')
            state = {k:np.array(sink.raw[k],copy=True) for k in INPUTS[2:]}
            freeze(frame)
            row['frozen'] = clock()-origin
            job = Future()
            queue.put((job,state,row,origin))
            seen = None
            while host.tick<N:
                target = (host.tick+1)*STEP
                if seen is None:
                    waiter.until(origin+target,job)
                    if job.done():
                        block,packet = job.result()
                        seen = clock()-origin
                if seen is not None and seen<=target:
                    break
                grip = sink.samples[-1][-4:] if sink.samples else START_GRIP
                sink.send(host,'hold',bytes(24)+grip)
            if host.tick==N:
                loop = clock()-origin
                if seen is None:
                    block,packet = job.result()
                    seen = clock()-origin
            first,n = slot(frame,seen,h)
            need(first==host.tick and (not n or row['writer'] in ('direct','skill')), 'stale proposal')
            if n:
                sink.send(host,row['writer'],block[:28*n])
                loop = clock()-origin
            row.update(seen=seen,first=first,count=n,applied=sha(block[:28*n]))
            rows.append(row)
            packets.append(packet)
            blocks.append(block)
        drain = clock()-origin
        tape = b''.join(sink.samples)
        return dict(version=VERSION,rows=rows,grants=host.grants,writes_ns=sink.writes,confirmed_ns=sink.done,
                    loop_ns=loop,drained_ns=drain,commands=sha(tape)),tape,blocks,packets
    finally:
        stop.set()
        queue.put(None)


def run(waiter,views,data,initial,text,advance,upper,skill=None,h=20):
    """Trusted synthetic tests only. This extension is not authorized for legacy physical trials."""
    from vla_diag_rua_physical_clock import answer,digest
    need(integer(h) and 1<=h<=20 and N%h==0,'bad horizon')
    queue,stop = SimpleQueue(),Event()

    def guarded(call):
        def ask(packet,cut):
            need(not stop.is_set(),'session closed before call')
            return call(packet,cut)
        return ask if call is not None else None

    with ThreadPoolExecutor(max_workers=1) as pool:
        worker = pool.submit(_loop,waiter,initial,text,advance,lambda f:views.freeze(data,f),queue,stop,h)
        while (item:=queue.get()) is not None:
            job,state,row,origin = item
            try:
                job.set_result(answer(views,text,state,row,guarded(upper),guarded(skill),h,origin))
            except BaseException as exc:
                job.set_exception(exc)
                break
        trace,tape,proposals,packets = worker.result()
    trace.update(screen=digest(views.screen))
    audit(trace,h,skill is not None,tape=tape,proposals=proposals)
    return trace,tape,proposals,packets
