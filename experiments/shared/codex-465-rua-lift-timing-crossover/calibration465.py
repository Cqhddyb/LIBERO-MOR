"""Freeze a clocked transfer standard from closed admission tapes, not a model evaluation."""
from pathlib import Path
import struct
import sys

HERE = Path(__file__).resolve().parent
S = HERE.parent
ROOT = S.parents[1]
BASE = S/'codex-464-rua-matched-live-fanout'
sys.path[:0] = [str(HERE),str(BASE),str(ROOT/'scripts'),str(S/'codex-459-atlas-oft-native-pairs')]
import instrument465 as instrument
import score464 as score
from score464 import lift, match, pin, valid, require, H, N, ARMS, encode
from vla_diag_rua_matched import sha

INDEX = 7
AT = instrument.AT
VERSION = 'clocked-lift-osc-delay-calibration-v1'


def source():
    start = score.select('438-07')
    require(start['index']==INDEX and INDEX in lift.ref.PILOT and N==instrument.N and H==instrument.H
            and AT==15*H, 'wrong calibration protocol')
    doc = lift.ref.ref.read(lift.ref.HERE/'pilot.json.gz')
    group, = [x for x in doc['groups'] if x['index']==INDEX]
    units = group['units'][:4]
    require(all(lift.load(u['motion']['signals'][AT-1],i//2) and
                lift.judge(u['motion']['signals'],i)['strict'] for i,u in enumerate(units)),
            'not a verified loaded hand-back')
    labels = [lift.task.generate(INDEX,j)[0]['instruction'] for j in range(4)]
    return start,units,labels


def materials(store,units):
    """Organizer only. Read the existing store once, never replay an old qualification ticket."""
    require(store.is_absolute() and store.resolve(strict=True)==store and not (store/'STOP').exists(), 'bad source')
    tapes = []
    for u in units:
        m = u['motion']
        key = m['key']
        old = store/key
        require(old.resolve(strict=True)==old and lift.read(old/'issued.spent')==key and
                lift.read(old/'verified.json')==u and lift.read(old/'measured.json')==dict(motion=m,wall_ns=u['wall_ns'])
                and lift.read(old/'replay.spent')==dict(motion=pin(m),commands=m['commands'])
                and pin(m)==u['replayed'],'unbound source motion')
        raw = (old/'applied.bin').read_bytes()
        require(sha(raw)==m['commands'] and len(raw)==N*28 and
                all(-1<=v<=1 for v, in struct.iter_unpack('<f',raw)),'bad source commands')
        tapes.append(raw)
    return tapes


def describe(tape):
    """Independent construction, including the six-axis/grip split and all applied bytes."""
    rows = list(struct.iter_unpack('<7f',tape))
    require(len(rows)==N and all(any(r[:6]) and r[6]==1. for r in rows[AT:AT+H]),'not a moving closed grip')
    variants = {}
    for n,name in ((1,'short'),(H,'long')):
        changed = rows[:]
        for t in range(AT,AT+n):
            changed[t] = (0.,0.,0.,0.,0.,0.,rows[t][6])
        raw = b''.join(struct.pack('<7f',*r) for r in changed)
        require(raw==instrument.truncate(tape,n),'independent mutation mismatch')
        variants[name] = raw
    a,b = variants.values()
    changed = [i for i in range(N) if a[28*i:28*(i+1)]!=b[28*i:28*(i+1)]]
    require(changed==list(range(AT+1,AT+H)) and len({sha(tape),sha(a),sha(b)})==3,'wrong intervention')
    return dict(source=sha(tape), common_gripper=sha(b''.join(tape[i+24:i+28] for i in range(0,len(tape),28))),
                common_prefix=sha(tape[:28*AT]),common_suffix=sha(tape[28*(AT+H):]),
                variants={k:dict(commands=sha(v),blocks=[sha(v[i:i+28*H]) for i in range(0,len(v),28*H)])
                          for k,v in variants.items()})


def variant(role,actor):
    return 'short' if (role in (0,3))==(actor in ('adaptive','brain')) else 'long'


def freeze(start,units,descriptions):
    require(len(descriptions)==4 and [m['source'] for m in descriptions]==[u['motion']['commands'] for u in units],
            'not the registered calibration material')
    for d in descriptions:
        a,b = (d['variants'][k] for k in ('short','long'))
        require(len(a['blocks'])==len(b['blocks'])==N//H and
                [j*H for j,(x,y) in enumerate(zip(a['blocks'],b['blocks'])) if x!=y]==[AT], 'mistimed divergence')
    identities = {k:pin([VERSION,k,[d['source'] for d in descriptions]]) for k in match.ROLES}
    plan = score.design(start,identities['brain'],identities['motor'],False)
    return dict(protocol=VERSION,exposure='same-request-admission-controller',qualification=lift.PILOT,
                calibration=descriptions,plan=plan,roles=[{a:variant(i,a) for a in ARMS} for i in range(4)],
                direct_request_at=AT,first_different_row=AT+1, reports=False, score=None)


def services(reg):
    return {k:pin(['instrument-service',reg['group'],k]) for k in match.ROLES}


def static(plan):
    keys = [pin(['qualification',VERSION,plan['start']])]
    for reg in plan['jobs']:
        keys.extend([reg['group'],*services(reg).values()])
        for arm in ARMS:
            key = reg['trials'][arm]
            keys.extend([key,pin(['world-reset',key]),pin(['replay',key])])
    require(len(set(keys))==len(keys)==61 and all(map(valid,keys)),'wrong or duplicate preclaims')
    return keys


def design(store):
    start,units,labels = source()
    tapes = materials(store,units)
    spec = freeze(start,units,list(map(describe,tapes)))
    static(spec['plan'])
    return spec,labels,tapes
