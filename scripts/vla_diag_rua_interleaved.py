"""Interleave live Hybrid objects on one thread. No models, simulators or clocks to score."""
from contextlib import ExitStack
from hashlib import sha256
import json

import numpy as np

if __package__:
    from .vla_diag_rua_hybrid import Hybrid, INPUTS
    from .vla_diag_rua_camera_check import Frames, RoleFrames, require
else:
    from vla_diag_rua_hybrid import Hybrid, INPUTS
    from vla_diag_rua_camera_check import Frames, RoleFrames, require

CAMERAS = ('front','wrist')
ROLES = ('planner','skill')
TICKS = (0,1,10,21,23)


def _pattern():
    y,x,c = np.indices((256,256,3),dtype=np.uint16)
    return (7*y+11*x+29*c)%251


class _Session:
    def __init__(self, number, grid, frames, host):
        self.number, self.grid = number,grid
        self.actual, self.captures, self.publications = [],[],[]
        self.observation = dict(zip(INPUTS[2:],(np.zeros(3),np.array([0.,0.,0.,1.]),np.zeros(2)),strict=True))
        self.commands = ((np.arange(23*7).reshape(23,7)*13+number*41)%251-125).astype('<f4')/128
        self.commands[::2,-1] = -0.0
        self.service = frames(self.capture,self.publish,version='interleaved-v1',
                              permissions={r:CAMERAS for r in ROLES})
        self.host = host('move',self.observation,self.step,budget=23,frames=self.service)
        self.images = sha256()
        self.denials = self.requests = 0

    def pixels(self,t,c):
        return ((self.grid+53*self.number+31*CAMERAS.index(c)+t)%251+1).astype(np.uint8)

    def capture(self,c):
        t = len(self.actual)
        self.captures.append((t,c))
        return self.pixels(t,c)

    def publish(self,t,c,role,x):
        require(t==len(self.actual) and role in ROLES and np.array_equal(x,self.pixels(t,c)),
                'wrong capture source, role or clock')
        self.publications.append((t,c,role))
        if role=='planner' and c=='wrist':
            x[:,128:] = 0
        if role=='skill' and c=='front':
            x[:,:128] = 0
        return x

    def read(self,t,c,role):
        x = self.host.read(c,frame=t,profile=role)
        y = self.pixels(t,c)
        if (role,c)==('planner','wrist'):
            y[:,128:] = 0
        elif (role,c)==('skill','front'):
            y[:,:128] = 0
        require(type(x) is np.ndarray and x.dtype==np.uint8 and x.flags.writeable and np.array_equal(x,y),
                f'wrong pixels at session {self.number}, tick {t}, {c}/{role}')
        self.images.update(x.tobytes())
        x.fill(255)
        self.requests += 1

    def step(self,u):
        require(type(u) is np.ndarray and u.dtype==np.float32 and u.shape==(7,), 'wrong command type')
        self.actual.append(u.astype('<f4',copy=False).tobytes())
        return self.observation

    def submit(self,t,n,token=None):
        receipt = self.host.submit(self.commands[t:t+n].tolist(),frame=t,lease=token)
        require(receipt==dict(start=t,end=t+n,remaining=23-t-n,writer='direct' if token is None else 'skill')
                and len(self.actual)==self.host.tick==t+n and self.host.remaining==23-t-n,
                'wrong writer receipt, step count or budget')
        require(b''.join(self.actual)==self.commands[:t+n].astype('<f4').tobytes(),'continuous command drift')

    def deny(self,op,*args,**kwargs):
        def snapshot():
            h = self.host
            return (h.tick,h.remaining,h.owner,h.events,len(self.actual),len(self.captures),len(self.publications))
        before = snapshot()
        try:
            op(*args,**kwargs)
        except ValueError:
            require(before==snapshot(),'refused operation affected its session')
            self.denials += 1
        else:
            raise ValueError('accepted a foreign, expired or stale request')

    def reject_token(self,foreign):
        self.deny(self.host.submit,self.commands[:1].tolist(),frame=self.host.tick,lease=foreign)
        self.deny(self.host.release,foreign,'completed')

    def check(self,mode):
        events = [dict(start=1,limit=21,end=21,reason='completed',remaining=2,returned=True,can_act=True)]
        require(self.host.events==events and self.host.owner=='closed' and self.host.remaining==0,
                'unexpected hand-back or final state')
        source = [(t,c) for t in TICKS for c in CAMERAS]
        require(sorted(self.captures)==sorted(source*(2 if mode=='separate' else 1)) and
                sorted(self.publications)==sorted((t,c,r) for t,c in source for r in ROLES),
                'wrong per-session sensor schedule')
        s = self.service
        require(s.requests==self.requests==40 and s.captures==len(self.captures) and
                s.hits==self.requests-s.captures and type(s.wait_ns) is int and s.wait_ns>0 and
                getattr(s,'published',20)==len(self.publications),'inaccurate camera counters')
        return dict(slot='ABCA'[self.number],generation=int(self.number==3),reads=self.requests,
                    captures=len(self.captures),published=len(self.publications),refusals=self.denials,
                    returned=len(events),commands=len(self.actual),images_sha256=self.images.hexdigest(),
                    actions_sha256=sha256(b''.join(self.actual)).hexdigest())


def _observe(group,t):
    # Visit other live worlds between the first read and a cache hit for the same profile.
    for j in range(4):
        for camera in CAMERAS:
            for s in group if j%2==0 else group[::-1]:
                role = ROLES[(s.number+t+int(j in (1,2)))%2]
                s.read(t,camera,role)
    for s in group:
        s.deny(s.host.read,'front',frame=t+1,profile='planner')


def check_interleaved(frame_factory,mode,host_factory=Hybrid):
    """Exercise a trusted in-process host factory. Not a test of thread or IPC safety."""
    require(mode in ('fanout','separate'),'declare the sampling mode')
    grid = _pattern()
    def create(i):
        return _Session(i,grid,frame_factory,host_factory)

    def begin(group,stack):
        _observe(group,0)
        for s in group:
            s.submit(0,1)
            s.token = stack.enter_context(s.host.delegate(20,frame=1))
        _observe(group,1)
        for s in group:
            require(s.host.owner=='skill','no active skill')
            s.submit(1,9,s.token)
        _observe(group,10)

    def finish(group):
        for s in group:
            s.submit(10,11,s.token)
            require(s.host.owner=='direct','control not returned at the requested tick')
            s.reject_token(s.token)
        _observe(group,21)
        for s in group:
            s.submit(21,2)
        _observe(group,23)

    with ExitStack() as leases:
        a,b,c = create(0),create(1),create(2)
        begin([a,b,c],leases)
        for left,right in ((a,b),(b,c),(c,a)):
            left.reject_token(right.token)
        finish([a])
        replacement = create(3)
        begin([replacement],leases)
        replacement.reject_token(a.token)
        for left,right in ((replacement,c),(c,b),(b,replacement)):
            left.reject_token(right.token)
        finish([replacement,b,c])
    reports = [s.check(mode) for s in (a,b,c,replacement)]
    totals = {key:sum(item[key] for item in reports) for key in
              ('reads','captures','published','commands','returned','refusals')}
    return dict(mode=mode,synthetic_sessions=4,logical_slots=3,physical_trials=0,model_calls=0,
                totals=totals,sessions=reports)


if __name__=='__main__':
    result = [check_interleaved(f,m) for f,m in ((Frames,'separate'),(RoleFrames,'fanout'))]
    require(all({k:v for k,v in x.items() if k!='captures'}=={k:v for k,v in y.items() if k!='captures'}
                for x,y in zip(result[0]['sessions'],result[1]['sessions'],strict=True)), 'different services')
    print(json.dumps(result,indent=2))
