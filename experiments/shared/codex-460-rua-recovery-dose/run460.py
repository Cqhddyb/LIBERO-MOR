"""Private-store controls for the fixed branches only. No authority or run-on-import."""
import gzip
import os
from pathlib import Path
import shutil
import sys
import time

sys.path.insert(0,str(Path(__file__).resolve().parent))
import dose460 as d
from dose460 import (HERE, ORDER, SOURCES, OLD, LONG, branch, canonical, digest, h, g, need, read, save, sha, source)

PLAN = '1572f18bd085803db3a1b2e07adf95fa28754c755254d775429c1e819583bd32'


def permit(spec, phase, issuer):
    need(digest(spec)==PLAN and phase in d.PHASES and h.valid(issuer), 'wrong scope')
    arms = spec['phases'][phase]['new']
    return dict(plan=PLAN, phase=phase, issuer=issuer, host=source(Path(__file__)),
                order=list(ORDER), keys=[key for a in ORDER for key in arms[a]])


def check_actor(actor, spec):
    need(set(p.name for p in actor.iterdir())=={*SOURCES,'observations','motor.bin','visual.bin'} and
         all(source(actor/k)==v for k,v in spec['code'].items()) and
         branch.motors(actor)==read(LONG/'design.json')['config']['heads'], 'unverified actor or motor')


def stage(folder, frozen, spec):
    folder.mkdir()
    (folder/'observations').mkdir()
    for name,path in {**SOURCES,**{k:frozen/k for k in ('motor.bin','visual.bin')}}.items():
        raw = path.read_bytes()
        with (folder/name).open('xb') as out:
            need(out.write(raw)==len(raw), 'short write')
    check_actor(folder,spec)


def private(store, plan, ev):
    batch = store/('batch-'+digest(plan))
    need(read(batch/'plan.json')==plan and read(batch/'evidence.json')==ev, 'wrong permanent store')
    for i,(j,r,t) in enumerate(zip(plan['registration']['jobs'],ev['ledger']['records'],ev['traces'],strict=True)):
        folder = store/j['key']
        tape = (folder/'applied.bin').read_bytes()
        measured = dict(record=r, trace={k:v for k,v in t.items() if k not in ('replayed','replay_ns')})
        if 'proposals' in ev:
            measured['proposal'] = g.proof(j['key'],(folder/'proposal.bin').read_bytes(),tape,t['blocks'],20)
            need(measured['proposal']==ev['proposals'][i], 'proposal or actuator changed')
        need(sha(tape)==t['commands'] and branch.block_hashes(tape)==[b['applied'] for b in t['blocks']]
             and read(folder/'issued.spent')==j['key'] and read(folder/'trace.json')==t
             and read(folder/'replay.spent')==dict(commands=t['commands'],motion=t['replayed'])
             and read(folder/'measured.json')==measured and sha((folder/'input.bddl').read_bytes())==j['bddl'],
             'missing or altered physical evidence')
    return read(batch/'result.json')


def fresh(data,phase,store,root,weights):
    cat,spec,info = data
    need(digest(spec)==PLAN and store.resolve(strict=True)==store and store.is_dir()
         and root.parent.resolve(strict=True)==root.parent and not os.path.lexists(root)
         and not any(p.is_relative_to(h.ROOT) for p in (store,root)) and not os.path.lexists(store/'STOP')
         and not (HERE/(phase+'.seal.json')).exists(), 'not a fresh private scope')
    branch.actor_check(weights,read(LONG/'design.json'))
    for arm in (*ORDER,'A1'):
        need(not any(os.path.lexists(store/k) for k in spec['phases'][phase]['new'][arm]), 'spent or unknown control')
        if arm!='S1':
            _,p = d.resolve(data,phase,arm)
            need(not os.path.lexists(store/('batch-'+digest(p))), 'existing batch')
    bases,half = info[phase]
    for p,_,ev,_ in bases.values():
        private(store,p,ev)
    private(store,d.resolve(data,phase,'K1')[1],half)
    if phase=='rest':
        d.check(data,'pilot')


def capacity(store,gb):
    import ctypes
    status = (ctypes.c_uint64*8)()
    status[0] = 64
    need(ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)) and
         status[2]>gb*2**30 and shutil.disk_usage(store).free>20*2**30 and not os.path.lexists(store/'STOP'),
         'local admission refused')
    return round(status[2]/2**30,3)


def measured(cat,store,base,plan):
    batch = store/('batch-'+digest(plan))
    ev = read(batch/'evidence.json')
    result = (g.verify(cat,base,plan,digest(plan),ev,digest(ev)) if base else
              h.verify(cat,plan,digest(plan),ev,digest(ev)))
    need(private(store,plan,ev)==result, 'different measured result')
    return ev


def verify_release(spec,phase,issuer):
    ticket = permit(spec,phase,issuer)
    need(read(HERE/(phase+'.release.json'))==ticket and read(HERE/'plan.json')==spec and
         source(HERE/'dose460.py')==spec['reader'] and g.sources()==spec['gain'], 'release or code drift')
    return ticket


def issue(data,phase,store,root,weights,issuer):
    import vla_diag_rua_gain_runtime as rt
    fresh(data,phase,store,root,weights)
    cat,spec,_ = data
    ticket = verify_release(spec,phase,issuer)
    for _ in range(3):
        print('startup GiB',capacity(store,10),flush=True)
        time.sleep(1)
    root.mkdir(mode=0o700)
    save(root/'release.spent',ticket)
    actor = root/'actor'
    stage(actor,weights,spec)
    short = None
    for arm in ORDER:
        verify_release(spec,phase,issuer)
        check_actor(actor,spec)
        base,p = d.resolve(data,phase,arm,short)
        upper = actor/('retry.py' if arm=='L1' else 'short.py')
        skill = actor/'direct.py'
        need(source(upper)==p['actor']['upper'] and source(skill)==p['actor']['skill'] and
             not os.path.lexists(root/'STOP') and not os.path.lexists(store/('batch-'+digest(p))), 'wrong agent or stop')
        print('admit',arm,digest(p),capacity(store,8),flush=True)
        save(root/(arm+'.spent'),p)
        if base:
            rt.dispatch(cat,base,p,digest(p),store,upper,skill)
        else:
            h.check_plan(cat,p,digest(p))
            rt.rt.dispatch(cat,p,digest(p),store,upper,skill)
        check_actor(actor,spec)
        ev = measured(cat,store,base,p)
        if arm=='S0':
            short = ev
        save(root/(arm+'.closed'),digest(ev))
    doc,report = collect(data,phase,store,root,issuer)
    save(root/'complete',dict(evidence=digest(doc),report=digest(report)))
    print('closed',digest(doc),digest(report),flush=True)


def collect(data,phase,store,root,issuer):
    cat,spec,_ = data
    need(verify_release(spec,phase,issuer)==read(root/'release.spent'), 'wrong release')
    actor = root/'actor'
    check_actor(actor,spec)
    doc = {'observations':{}}
    for arm in ORDER:
        base,p = d.resolve(data,phase,arm,doc.get('S0'))
        ev = doc[arm] = measured(cat,store,base,p)
        need(read(root/(arm+'.closed'))==digest(ev) and read(root/(arm+'.spent'))==p, 'incomplete arm')
    for job,t in zip(p['registration']['jobs'],doc['L1']['traces'],strict=True):
        obs,_ = branch.observation(actor,t,job)
        doc['observations'][obs['packets'][1]] = obs
    need(set(doc['observations'])=={p.name for p in (actor/'observations').iterdir()}, 'unregistered decision records')
    return doc,d.audit(data,phase,doc)


def publish(data,phase,store,root,issuer):
    doc,report = collect(data,phase,store,root,issuer)
    seal = read(root/'complete')
    need(seal==dict(evidence=digest(doc),report=digest(report)), 'missing full closure')
    raw = (canonical(doc)+'\n').encode('ascii')
    need(not any(x in raw for x in (b'@',b'D:/',b'/data/',b'GPU-',b'.bin',b'raw.json')), 'private fields')
    with (HERE/(phase+'.json.gz')).open('xb') as f:
        f.write(gzip.compress(raw,mtime=0))
    save(HERE/(phase+'.seal.json'),seal)
    need(d.check(data,phase)==report, 'published result mismatch')
    return report
