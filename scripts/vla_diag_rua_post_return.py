"""Trusted host probe: a completed RUA grant need not imply downstream actuation.

The participant must never receive this object, the failure location, the
capture callback or the evaluator state. Positions in this module are zero-based.
"""
from hashlib import sha256
import struct
from time import monotonic_ns

if __package__:
    from . import vla_diag_atlas_ordered_alignment as task
else:
    import vla_diag_atlas_ordered_alignment as task

need = task.need
VERSION = 'rua-ordered-post-return-v1'
RETURNS = (140, 420)
LENGTH = 20
PHOTOS = (0,120,140,160,280,400,420,440,560)
VIEWS = ('agentview','robot0_eye_in_hand')
BOUNDARIES = (0,140,160,420,440,560)


def sha(data):
    return sha256(data).hexdigest()


def pin(x):
    return task.atlas.sha(task.atlas.canonical(x))


def valid(x):
    return type(x) is str and len(x) == 64 and all(c in '0123456789abcdef' for c in x)


def promised():
    return [dict(start=t-LENGTH, limit=t, end=t, reason='completed', remaining=task.TICKS-t,
                 returned=True, can_act=True) for t in RETURNS]


def writer(t):
    return 'skill' if any(r-LENGTH <= t < r for r in RETURNS) else 'direct'


def receipt(t):
    return dict(start=t, end=t+1, remaining=task.TICKS-t-1, writer=writer(t))


def check_fault(fault):
    need(fault is None or type(fault) is int and fault in RETURNS, 'unknown post-return interval')


def transport(before, after, original, fault):
    """Recount private little-endian tapes without NumPy, including the sign of gripper zero."""
    check_fault(fault)
    need(all(type(b) is bytes and len(b) == 28*task.TICKS for b in (before, after, original)), 'short tape')
    mismatch = []
    first_change = None
    first_request = None
    for t in range(task.TICKS):
        a, b, ref = [x[28*t:28*(t+1)] for x in (before, after, original)]
        need(all(-1 <= v <= 1 for v in struct.unpack('<7f',a)+struct.unpack('<7f',ref)), 'invalid OSC')
        blank = fault is not None and fault <= t < fault+LENGTH
        need(b == (bytes(24)+a[24:] if blank else a), 'wrong failure site, changed gripper or extra distortion')
        if a != b:
            mismatch.append(t)
        if first_request is None and a != ref:
            first_request = t
        if fault is not None and t >= fault+LENGTH and first_change is None and b != ref:
            first_change = t
    chunks = [sha(after[28*a:28*b]) for a,b in zip(BOUNDARIES,BOUNDARIES[1:])]
    return dict(proposed=sha(before), applied=sha(after), segments=chunks, changed=mismatch,
                first_request_change=first_request, first_write_change_after=first_change)


def audit(meta, fault):
    check_fault(fault)
    need(set(meta) == {'fault','wall_ns','photos','grants','retired','receipts','camera_ns','captures','hits',
                       'reads','ticks','physical_ns'} and task.atlas.canonical(meta['fault']) == task.atlas.canonical(fault),
         'unexpected metadata')
    need(all(type(meta[k]) is int for k in ('wall_ns','camera_ns','captures','hits','reads','ticks','physical_ns'))
         and 0 < meta['camera_ns'] <= meta['wall_ns'] < task.WALL_NS and 0 < meta['physical_ns'] <= meta['wall_ns']
         and meta['ticks'] == task.TICKS, 'wall or physical count')
    need(pin(meta['grants']) == pin(promised()) and pin(meta['retired']) == pin(list(RETURNS)) and
         meta['receipts'] == pin([receipt(t) for t in range(task.TICKS)]), 'missing hand-back or wrong writer')
    n = len(PHOTOS)*len(VIEWS)
    need((meta['reads'],meta['captures'],meta['hits']) == (2*n,n,n) and type(meta['photos']) is list
         and len(meta['photos']) == n and all(valid(p) for p in meta['photos']), 'bad camera accounting')


def execute(instruction, initial, source, apply, capture, fault, *, clock=monotonic_ns):
    """Return the private requested/actual tapes and a shareable receipt.

    `source` is a trusted iterator of float32[7] commands. `apply` advances exactly
    one physical tick, returning the next observation. The budget starts before
    the first capture, includes two reads per view, and never restarts.
    """
    import numpy as np
    if __package__:
        from .vla_diag_rua_fixture import FixtureHybrid, Frames
    else:
        from vla_diag_rua_fixture import FixtureHybrid, Frames
    check_fault(fault)
    sent, actual, photos, replies, retired = [], [], [], [], []
    start = last = clock()

    def elapsed():
        nonlocal last
        now = clock()
        need(type(now) is int and now >= last and now-start < task.WALL_NS, 'deadline or clock regression')
        last = now
        return now-start

    def step(u):
        t = len(actual)
        need(len(sent) == t+1 and u.tobytes() == sent[t].tobytes(), 'wire distortion before actuator')
        v = u.copy()
        if fault is not None and fault <= t < fault+LENGTH:
            v[:6] = 0.
        elapsed()
        raw = apply(v.copy())
        actual.append(v)
        return raw

    frames = Frames(capture, lambda t,c,p,x:x, version=VERSION, permissions={'shared':VIEWS})
    host = FixtureHybrid(instruction,initial,step,budget=task.TICKS,frames=frames)

    def photo(t):
        for view in VIEWS:
            elapsed()
            x = host.read(view,frame=t,profile='shared')
            h = sha(x.tobytes())
            x.fill(0)
            y = host.read(view,frame=t,profile='shared')
            need(sha(y.tobytes()) == h and host.tick == t == len(actual), 'aliased or wrong-frame camera')
            y.fill(255)
            photos.append(h)

    def write(t, token=None):
        if t in PHOTOS:
            photo(t)
        elapsed()
        u = next(source)
        need(isinstance(u, np.ndarray) and u.dtype == np.float32 and u.shape == (7,) and np.isfinite(u).all()
             and np.max(abs(u)) <= 1, 'invalid OSC command')
        sent.append(u.copy())
        result = host.submit([u.tolist()],frame=t,lease=token)
        need(result == receipt(t) and host.tick == len(actual) == t+1, 'unconfirmed writer')
        replies.append(result)

    for begin in range(0, task.TICKS, LENGTH):
        if begin+LENGTH not in RETURNS:
            for t in range(begin,begin+LENGTH):
                write(t)
            continue
        with host.delegate(LENGTH,frame=begin) as token:
            for t in range(begin,begin+LENGTH):
                write(t,token)
        end = begin+LENGTH
        need(host.owner == 'direct' and host.tick == end, 'authority not returned')
        try:
            host.submit([sent[-1].tolist()], frame=end, lease=token)
        except ValueError:
            need(host.tick == end == len(actual) and host.owner == 'direct', 'retired writer advanced state')
            retired.append(end)
        else:
            raise ValueError('retired writer accepted')
    physical_ns = elapsed()
    need(host.owner == 'closed' and host.remaining == 0, 'unexpected physical budget')
    photo(task.TICKS)
    meta = dict(fault=fault, ticks=host.tick, physical_ns=physical_ns, wall_ns=elapsed(), photos=photos,
                camera_ns=frames.wait_ns, reads=frames.requests, hits=frames.hits, captures=frames.captures,
                receipts=pin(replies), grants=host.events, retired=retired)
    audit(meta, fault)
    return np.stack(sent).astype('<f4'), np.stack(actual).astype('<f4'), meta
