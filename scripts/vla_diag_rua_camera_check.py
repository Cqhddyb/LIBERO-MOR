"""Probe a trusted same-source camera adapter with generated images only. No robot or agent."""
import json

import numpy as np

if __package__:
    from .vla_diag_rua_role_frames import RoleFrames, Frames
else:
    from vla_diag_rua_role_frames import RoleFrames, Frames


def require(value, message):
    if not value:
        raise ValueError(message)


def denied(func, *args):
    try:
        func(*args)
    except ValueError:
        return
    raise ValueError('expected refusal for an invalid read or repeated binding')


def check_factory(factory, mode):
    """Exercise an in-process trusted adapter, not arbitrary untrusted policy code.

    The factory receives (capture, publish, version=..., permissions=...). Its result
    must implement bind(), read(tick, camera, role) and the Frames accounting fields.
    Mode is a declaration, not an optimization chosen after observing the counts.
    """
    require(mode in ('fanout','separate') and callable(factory),'declare a cache policy and factory')
    cameras = ('front','wrist')
    roles = ('planner','skill')
    grid = np.indices((256,256,3),dtype=np.uint16)
    pattern = grid[0]*7 + grid[1]*13 + grid[2]*31
    totals = dict(requests=0,captures=0,published=0,hits=0)
    for instance in range(2):
        reads = 0
        calls,variants = [],[]
        tick = 0

        def truth(c):
            return ((pattern + tick + 23*instance + 43*cameras.index(c))%251+1).astype(np.uint8)

        def capture(c):
            calls.append((tick,c))
            return truth(c)

        def publish(t,c,role,img):
            require(t==tick and role in roles and np.array_equal(img,truth(c)),
                    'wrong source, capture tick or profile')
            variants.append((tick,c,role))
            if t==140 and c=='front':
                img.fill(0)
            elif role=='planner' and c=='wrist':
                img[:,128:] = 0
            elif role=='skill' and c=='front':
                img[:,:128] = 0
            return img

        adapter = factory(capture,publish,version='role-view-test-v1',permissions={r:cameras for r in roles})
        denied(adapter.read,0,'front','planner')
        adapter.bind()
        denied(adapter.bind)
        for j in range(29):
            tick = 10*j
            denied(adapter.read,tick,'debug','skill')
            denied(adapter.read,tick,'front','unknown')
            order = roles if (j+instance)%2==0 else roles[::-1]
            for role in order+order[::-1]:
                for c in cameras:
                    result = adapter.read(tick,c,role)
                    expected = truth(c)
                    if c=='front' and tick==140:
                        expected = np.zeros_like(expected)
                    elif (c,role)==('front','skill'):
                        expected = np.where(grid[1]<128,0,expected)
                    elif (c,role)==('wrist','planner'):
                        expected = np.where(grid[1]>=128,0,expected)
                    require(type(result) is np.ndarray and result.dtype==np.uint8 and result.flags.writeable
                            and np.array_equal(result,expected),f'wrong pixels at {instance}:{tick}:{role}:{c}')
                    result.fill(255)
                    reads += 1
            if tick:
                denied(adapter.read,tick-1,'front','planner')
        expected_calls = [(t,c) for t in range(0,281,10) for c in cameras]
        expected_variants = [(t,c,r) for t,c in expected_calls for r in roles]
        require(sorted(calls)==sorted(expected_calls*(2 if mode=='separate' else 1)) and
                sorted(variants)==sorted(expected_variants),'wrong capture or publication schedule')
        measured = dict(requests=reads,captures=len(calls),published=len(variants),hits=reads-len(calls))
        for key,count in measured.items():
            if key!='published' or hasattr(adapter,key):
                recorded = getattr(adapter,key,None)
                require(type(recorded) is int and recorded==count,'invalid counter: '+key)
            totals[key] += count
        require(type(adapter.wait_ns) is int and adapter.wait_ns>0,'unmeasured service time')
    return dict(mode=mode,synthetic_sessions=2,**totals,physical_trials=0,model_calls=0)


if __name__=='__main__':
    print(json.dumps([check_factory(Frames,'separate'),check_factory(RoleFrames,'fanout')],indent=2))
