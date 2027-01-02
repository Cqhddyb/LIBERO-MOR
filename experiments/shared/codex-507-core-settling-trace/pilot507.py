"""Organizer-side export for four private CPU starts, in a fixed order. No simulator imports."""
import hashlib
import math
import struct

MODES = ('on','off','off','on')
PAIRS = {'on_repeat':(0,3),'off_repeat':(1,2),'first':(0,1),'second':(3,2)}
ENV = dict(python='3.10.12',numpy='1.24.3',scipy='1.13.1',robosuite='1.4.1',mujoco='3.4.0',
           numba='0.68.1',llvmlite='0.50.0',bddl='1.0.1')
BUNDLE = '9182ec723921c22d82efaf5ded18ab3cf42772bb1d0b34970d0032a02f1fe190'


def check(x, label):
    if not x:
        raise ValueError(label)


def independent(left,right,d):
    """Recompute all deltas using scalar packing and a second distance implementation."""
    def word(v):
        return struct.pack('<d',v)
    def count(a,b):
        return sum(word(x)!=word(y) for x,y in zip(a,b,strict=True))
    def largest(a,b):
        return max(map(lambda x,y:abs(x-y),a,b))
    def dist(a,b):
        return math.sqrt(math.fsum((x-y)**2 for x,y in zip(a,b,strict=True)))*1000
    for doc in (left,right):
        h = hashlib.sha256()
        r = doc['packet']['frames'][-1]
        for v in [r['time']]+r['qpos']+r['qvel']:
            h.update(word(v))
        check(h.hexdigest()==doc['packet']['handover'],'independent handover')
    for x,y,r in zip(left['packet']['frames'],right['packet']['frames'],d['stages'],strict=True):
        check(r['stage']==x['stage']==y['stage'] and r['time_s']==abs(x['time']-y['time']) and
              r['time_exact']==(word(x['time'])==word(y['time'])) and r['goal_equal']==(x['goal']==y['goal']) and
              r['contacts_equal']==(set(map(tuple,x['pairs']))==set(map(tuple,y['pairs']))), 'scalar fields')
        for name in ('qpos','qvel','eef','target'):
            n = count(x[name],y[name])
            check(r[name+'_exact']==(n==0),'vector bits')
            if name in ('qpos','qvel'):
                r[name+'_changed'] = n
                check(r[name+'_max']==largest(x[name],y[name]),'coordinate peak')
            else:
                check(math.isclose(r[name+'_mm'],dist(x[name],y[name]),rel_tol=1e-14,abs_tol=0.),'point distance')
        check(r['state_exact']==(r['time_exact'] and r['qpos_exact'] and r['qvel_exact']),'state bits')


def summarize(records,w):
    check(len(records)==4,'four receipts required')
    for expected,doc in zip(MODES,records,strict=True):
        packet = w.validate(doc)['packet']
        check(packet['jit']==expected and packet['versions']==ENV,'run provenance')
    out = {}
    for name,(i,j) in PAIRS.items():
        left,right = records[i],records[j]
        d = w.compare(left,right)
        independent(left,right,d)
        out[name] = {k:d[k] for k in ('stages','peak','first_difference','identical_trace','handover_exact',
                                     'references','restored_as_source')}
    repeat = all(out[k]['identical_trace'] for k in ('on_repeat','off_repeat'))
    if repeat:
        check(out['first']==out['second'],'cross contrasts disagree')
    return dict(schema='core-settling-pilot-v1', protocol=w.pin(w.PROTOCOL), bundle=BUNDLE, stack=ENV,
                modes=list(MODES), receipts=[doc['receipt'] for doc in records],
                shape=records[0]['packet']['shape'],repeatable=repeat, pairs=out, models=0)
