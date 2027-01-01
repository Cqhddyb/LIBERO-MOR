"""Standalone RUA host jitter preflight. No policy, physics, or device, and never a Pace score."""
import argparse
from concurrent.futures import Future, wait
from contextlib import contextmanager
import ctypes as c
from pathlib import Path
import sys
from threading import Lock
from time import perf_counter_ns as clock, sleep

sys.path.insert(0,str(Path(__file__).resolve().parent))
from vla_diag_pair_host import canonical, digest, need, read, save, source

VERSION = 'rua-host-wakeup-v1'
ORDER = 'ABBA'
N = 280
WINDOW = 18_000_000
LIMIT = 15_000_000


class Timer:
    """Single consumer. Neither timer expiration nor Future notification authorizes a command."""
    def __init__(self):
        need(sys.platform=='win32','Windows high-resolution timer required; no fallback')
        kernel = c.WinDLL('kernel32',use_last_error=True)
        ptr, word, flag = c.c_void_p, c.c_uint32, c.c_int

        def api(name,ret,*args):
            fn = getattr(kernel,name)
            fn.restype,fn.argtypes = ret,args
            return fn

        create = api('CreateWaitableTimerExW',ptr,ptr,c.c_wchar_p,word,word)
        event = api('CreateEventW',ptr,ptr,flag,flag,c.c_wchar_p)
        self.arm = api('SetWaitableTimer',flag,ptr,c.POINTER(c.c_int64),c.c_long,ptr,ptr,flag)
        self.block = api('WaitForMultipleObjects',word,word,c.POINTER(ptr),flag,word)
        self.signal = api('SetEvent',flag,ptr)
        self.reset = api('ResetEvent',flag,ptr)
        self.free = api('CloseHandle',flag,ptr)
        self.exclusive, self.gate = Lock(), Lock()
        self.active = None
        self.timer = create(None,None,0x2,0x00100002)  # high resolution; synchronize and modify state
        if not self.timer:
            raise c.WinError(c.get_last_error())
        self.event = event(None,False,False,None)
        if not self.event:
            error = c.get_last_error()
            self.free(self.timer)
            raise c.WinError(error)
        self.handles = (ptr*2)(self.timer,self.event)

    def __enter__(self):
        return self

    def __exit__(self,*args):
        with self.exclusive, self.gate:
            if self.timer:
                a,b = self.free(self.timer),self.free(self.event)
                self.timer = self.event = self.active = None
                need(a and b, 'handle close failed')

    def until(self, due, pending=None):
        """Return early only for a completed future. The caller must still check actual receipt time."""
        need(type(due) is int and due>0 and (pending is None or isinstance(pending,Future)), 'bad clock or request')
        need(self.exclusive.acquire(blocking=False), 'one waiter only')
        try:
            need(self.timer is not None and self.reset(self.event), 'closed or failed timer')
            if pending is not None:
                token = object()
                with self.gate:
                    self.active = token

                def notify(_):
                    with self.gate:
                        if self.active is token:
                            need(self.signal(self.event), 'signal failed')

                pending.add_done_callback(notify)
            while True:
                ready = pending is not None and pending.done()
                left = due-clock()
                if left<=0 or ready:
                    return ready and left>=0
                # A negative due time is relative. Round up to the next 100 ns, then recheck the monotonic clock.
                interval = c.c_int64(-((left+99)//100))
                need(self.arm(self.timer,c.byref(interval),0,None,None,False), 'timer failed')
                n = 1 if pending is None else 2
                need(self.block(n,self.handles,False,0xffffffff)<n, 'timer wait failed')
        finally:
            with self.gate:
                self.active = None  # late callbacks cannot signal another request, even after close
            self.exclusive.release()


@contextmanager
def resolution():
    api = c.windll.winmm
    need(api.timeBeginPeriod(1)==0,'1 ms timer request failed')
    try:
        yield
    finally:
        need(api.timeEndPeriod(1)==0,'failed to release timer request')


def distribution(samples):
    a = sorted(samples)
    n = len(a)
    need(n and all(type(v) is int and v>=0 for v in a), 'invalid interval')
    return dict(n=n, p50_ns=a[(n-1)//2], p95_ns=a[(95*n-1)//100], max_ns=a[-1])


def summary(samples):
    out = distribution(samples)
    out['outside_ns_budget'] = sum(x>=LIMIT for x in samples)
    out['candidate'] = out['outside_ns_budget']==0 and out['p95_ns']<=5_000_000
    return out


def score(rounds):
    need(type(rounds) is list and len(rounds)==len(ORDER),'missing rounds')
    out, pools = [], {k:dict(ready=[],pending=[]) for k in 'AB'}
    for label,row in zip(ORDER,rounds,strict=True):
        a = row['lag_ns']
        need(row['path']==label and type(a) is list and len(a)==N, 'wrong round or count')
        part = dict(ready=a[::2],pending=a[1::2])
        for kind,x in part.items():
            pools[label][kind].extend(x)
        out.append(dict(path=label,**{k:summary(x) for k,x in part.items()}))
    combined = {label:{k:summary(x) for k,x in arms.items()} for label,arms in pools.items()}
    eligible = {k:all(row[mode]['candidate'] for row in out if row['path']==k for mode in ('ready','pending'))
                for k in pools}
    return dict(rounds=out,combined=combined,waiter_only=eligible,physical_eligible=None,pace_score=None)


def profile():
    need(sys.platform=='win32' and sys.flags.isolated and sys.flags.dont_write_bytecode, 'run python -B -I -S')
    rounds = []
    with resolution(), Timer() as t:
        for path in ORDER:
            samples = []
            for i in range(N):
                pending = Future() if i%2 else None
                due = clock()+WINDOW
                if path=='A':
                    if pending is not None:
                        while not pending.done() and (left:=due-clock())>0:
                            wait([pending],timeout=left/1e9)
                    while (left:=due-clock())>0:
                        sleep(left/1e9)
                else:
                    need(not t.until(due,pending), 'unexpected readiness')
                samples.append(clock()-due)
            rounds.append(dict(path=path,lag_ns=samples))
    return dict(schema=VERSION,python=sys.version.split()[0],source=source(Path(__file__)),synthetic=True,
                period_ms=1,window_ns=WINDOW,margin_ns=LIMIT,raw=rounds,summary=score(rounds))


def verify(doc,pin):
    need(digest(doc)==pin and doc['schema']==VERSION and doc['synthetic'] is True and
         doc['source']==source(Path(__file__)) and (doc['period_ms'],doc['window_ns'],doc['margin_ns'])==(1,WINDOW,LIMIT),
         'unbound clock settings or code')
    result = score(doc['raw'])
    need(canonical(result)==canonical(doc['summary']), 'changed host readiness')
    return result


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument('--new',type=Path,help='Windows local timer test, new output only')
    mode.add_argument('--verify',nargs=2,metavar=('PATH','PIN'),help='portable: recount a sealed run')
    opt = cli.parse_args()
    if opt.new:
        need(opt.new.parent.is_dir() and not opt.new.exists(),'new file only')
        doc = profile()
        pin = digest(doc)
        result = verify(doc,pin)
        save(opt.new,doc)
    else:
        file,pin = opt.verify
        result = verify(read(Path(file)),pin)
    print('Artificial timer only, not a robot qualification or Pace score.')
    print(canonical(result))
    print('SHA-256',pin)
