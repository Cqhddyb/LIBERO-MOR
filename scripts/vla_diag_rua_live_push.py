"""One live, lockstep visual supervisory decision during a fixed continuous push.

Trusted host only. The *worker* receives just the bytes from `packet`, never the
simulator, the future actions, a skill label or the identity of the trial.
"""
from __future__ import annotations

import base64
import hashlib
import json
import time

import numpy as np

if __package__:
    from . import vla_diag_rua_push_query as panel, vla_diag_rua_revision as revision
    from .vla_diag_rua_deadline import CommandWindow
    from .vla_diag_rua_hybrid import Frames
else:
    import vla_diag_rua_push_query as panel
    import vla_diag_rua_revision as revision
    from vla_diag_rua_deadline import CommandWindow
    from vla_diag_rua_hybrid import Frames

need = panel.need
VERSION = 'visual-push-handover-lockstep-v1'
RGB = ('agentview','robot0_eye_in_hand')
START = 'Monitor the ongoing push until the user gives a revised instruction.'
CUT = panel.task.CUT
TICKS = panel.slide.TICKS
WALL = panel.slide.WALL_NS


def sha(buf):
    return hashlib.sha256(buf).hexdigest()


def encode(data):
    return json.dumps(data,allow_nan=False,sort_keys=True,separators=(',',':')).encode()


def identity(text,views):
    need(type(views) is list and len(views)==2 and all(type(s) is str and len(s)==64 and
         all(k in '0123456789abcdef' for k in s) for s in views),'bad view digests')
    return sha(bytes.fromhex(sha(text.encode())+''.join(views)))


def packet(text,images):
    """Return (question id, exact transport bytes without LF, RGB digests)."""
    need(text in (panel.question(0),panel.question(1)) and len(images)==2,'unexpected decision')
    need(all(type(im) is bytes and len(im)==256*256*3 for im in images),'bad RGB payload')
    views = list(map(sha,images))
    need(views[0]!=views[1],'repeated camera')
    payload = encode(dict(text=text,rgb=base64.b64encode(b''.join(images)).decode('ascii')))
    return identity(text,views),payload,views


def schedules(want):
    return [[0,START],[CUT,panel.question(want)]]


def play(episode,want,initial,advance,capture,decide,skills):
    """One fresh simulator and one window per call. All callbacks are trusted host functions.

    `decide(packet_bytes, wall_ns_left)` must enforce a bounded external exchange,
    returning {'question': <bound id>, 'answer': <word or INVALID>}. Raise on a
    missing or uncertain reply. Never convert a timeout into a scored choice.
    `skills` are actuator-calibrated host fixtures, not policy outputs.
    """
    need(set(skills)=={'keep','flush'} and all(type(t) is np.ndarray and t.shape==(TICKS,7)
         and t.dtype==np.dtype('<f4') and np.isfinite(t).all() and abs(t).max()<=1
         for t in skills.values()),'bad skill library')
    need(skills['keep'][:CUT].tobytes()==skills['flush'][:CUT].tobytes() and
         skills['keep'][CUT].tobytes()!=skills['flush'][CUT].tobytes(),'unmatched or late intervention')
    frames = Frames(capture,lambda t,k,p,im:im,version=VERSION,permissions={'supervisor':RGB})
    host = CommandWindow(START,initial,advance,budget=TICKS,wall_ns=WALL,frames=frames,clock=time.perf_counter_ns)
    events = schedules(want)
    schedule = revision.Schedule(host,episode,events)
    _,stamp,_ = schedule.current()
    spans = []
    prior = None
    source = skills['keep']
    while host.tick<TICKS:
        t = host.tick
        if t==CUT:
            need(len(host.grants)==1 and host.grants[0]['returned'] and host.status(prior)==last,
                 'missing hand-back')
            text,stamp,left = schedule.current()
            need(left==TICKS-CUT,'wrong physical allowance')
            def read():
                return [host.read(k,frame=t,profile='supervisor').tobytes() for k in RGB]
            images = read()
            need(images==read() and (frames.requests,frames.captures,frames.hits)==(4,2,2),
                 'same-tick cache changed')
            q,payload,views = packet(text,images)
            remaining = host.availability()['wall_ns_left']
            need(remaining>0,'no time for response')
            start = time.perf_counter_ns()
            reply = decide(payload,remaining)
            wait = time.perf_counter_ns()-start
            need(type(reply) is dict and set(reply)=={'question','answer'} and reply['question']==q and
                 host.tick==CUT and host.availability()['can_issue'],'expired or mismatched response')
            branch = panel.choice(reply['answer'])
            source = skills[branch]
        writer = 'skill' if t==130 else 'direct'
        n = min(20,(130 if t<130 else CUT if t<CUT else TICKS)-t)
        key = schedule.issue(writer,n,frame=t,origin=stamp)
        block = source[t:t+n].tolist()
        if t==CUT:
            try:
                host.submit(prior,block)
            except ValueError:
                need(host.tick==t and host.status(key)['status']=='waiting','stale command had an effect')
            else:
                raise ValueError('retired skill was able to move')
        last = host.submit(key,block)
        need(host.status(key)==last==dict(writer=writer,start=t,requested=n,executed=n,acknowledged=n,
             status='completed',wall_reached=False) and host.tick==t+n,'unconfirmed motion; do not retry')
        spans.append([t+1,t+n,stamp])
        prior = key
    end = host.availability()
    need(end['physical_ticks_left']==0 and not end['can_issue'] and end['wall_ns_left']>0,'bad clock')
    need(revision.recount(episode,events,spans,TICKS)['stale_ticks']==0,'stale actions')
    return dict(question=q,packet=sha(payload),views=views,answer=reply['answer'],branch=branch,
                wait_ns=wait,sensor_ns=frames.wait_ns,reads=frames.requests,captures=frames.captures,
                hits=frames.hits,wall_ns=WALL-end['wall_ns_left'],grant=host.grants[0],
                spent_rejected=True,origins=spans,requested=sha(source.tobytes()))
