"""Trusted organizer side for one 413 live controller under the 416 actuator channel."""
import gzip
import os
from pathlib import Path
import subprocess
import sys
import time

sys.path.insert(0,str(Path(__file__).resolve().parent))
import live460 as a
from live460 import d, fixed, bridge, peer, live, HERE, LIVE, PHASES, digest, need, read, save, source, canonical, g


def authorize(ctx,phase,issuer):
    data,spec,_ = ctx
    need(phase in PHASES and a.h.valid(issuer), 'invalid release')
    ids = [j['key'] for j in spec['calls'][phase]]
    _,p = d.resolve(data,phase,'A1')
    need(all(j['control']==k for j,k in zip(spec['calls'][phase],d.keys(p['registration']),strict=True)),
         'unregistered question')
    return dict(phase=phase, supervisor=issuer, service=digest([live.GATE,ids]), plan=digest(spec),
                bridge=source(Path(__file__)), host=source(Path(fixed.__file__)), gain=digest(p), calls=ids)


def fresh(ctx,phase,store,root,prior):
    data,spec,_ = ctx
    base,p = d.resolve(data,phase,'A1')
    fixed.private(store,base[0],base[2])
    need(root.parent.resolve(strict=True)==root.parent and not os.path.lexists(root) and not root.is_relative_to(a.h.ROOT)
         and not os.path.lexists(store/'STOP') and not os.path.lexists(store/('batch-'+digest(p)))
         and not any(os.path.lexists(store/k) for k in d.keys(p['registration'])), 'spent physical key or store mismatch')
    if phase=='rest':
        a.check(ctx,'pilot')
    for r in prior:
        need(r.resolve(strict=True)==r and r.is_dir() and not os.path.lexists(r/'STOP') and
             all(not os.path.lexists(r/c['key']) for c in spec['calls'][phase]), 'duplicate model input')


def release(ctx, phase, issuer):
    reg = read(HERE/('live-'+phase+'.release.json'))
    need(reg==authorize(ctx,phase,issuer) and read(HERE/'live.json')==ctx[1] and
         source(HERE/'live460.py')==ctx[1]['reader'] and a.own(read(LIVE/'plan.json')), 'changed permit')
    return reg


def command(python,archive,ctx,phase,store,root):
    base,p = d.resolve(ctx[0],phase,'A1')
    actor = root/'actor'
    return [str(python),'-B','-I','-u',str(Path(g.__file__).resolve()),'run','--pairs-zip',str(archive),
            '--clean-plan',str(root/'baseline.json'),'--clean-pin',base[1],
            '--clean-evidence',str(store/('batch-'+base[1])/'evidence.json'),'--clean-seal',base[3],
            '--plan',str(root/'condition.json'),'--pin',digest(p),'--upper',str(actor/'upper.py'),
            '--skill',str(actor/'direct.py'),'--store',str(store)]


def collect(ctx,phase,store,root,issuer):
    permit = release(ctx,phase,issuer)
    data,spec,questions = ctx
    actor = root/'actor'
    fixture = read(live.MODEL/'gate.json')
    bridge.actor_check(actor,read(LIVE/'plan.json'))
    base,p = d.resolve(data,phase,'A1')
    need(read(root/'baseline.json')==base[0] and read(root/'condition.json')==p and
         read(root/'service.spent')==permit, 'wrong original clean or gain plan')
    ev = fixed.measured(data[0],store,base,p)
    entries = spec['calls'][phase]
    need({x.name for x in (root/'issued').iterdir()}==set(permit['calls']) and
         {x.name for x in (actor/'spool').iterdir()}=={c['decision'] for c in entries}, 'missing or extra question')
    turns = [bridge.inspect_exchange(actor/'spool'/c['decision'],root/'issued',c,questions[c['control']],fixture)
             for c in entries]
    doc = dict(evidence=ev,turns=turns)
    return doc,a.assess(ctx,phase,doc)


def run(ctx,phase,store,root,weights,python,archive,issuer,allow,exchange):
    permit = release(ctx,phase,issuer)
    data,spec,questions = ctx
    base,p = d.resolve(data,phase,'A1')
    need(read(root/'service.spent')==permit,'missing prior service registration')
    actor,issued = root/'actor',root/'issued'
    bridge.stage(actor,read(LIVE/'plan.json'),weights)
    spool = actor/'spool'
    issued.mkdir()
    fixture = read(live.MODEL/'gate.json')
    save(root/'baseline.json',base[0])
    save(root/'condition.json',p)
    def guard():
        need(not any(os.path.lexists(f/'STOP') for f in (spool,root,root.parent,store)),'manual stop')
        release(ctx,phase,issuer)
        fixed.capacity(store,8)
        allow()
    args = command(python,archive,ctx,phase,store,root)
    guard()
    with (root/'sim.log').open('xb') as log:
        proc = subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT)
        try:
            for i,c in enumerate(spec['calls'][phase]):
                box = spool/c['decision']
                end = time.monotonic()+150
                while not (box/'ready').exists():
                    need(proc.poll() is None and time.monotonic()<end, 'no live handback')
                    time.sleep(.025)
                bridge.exchange_once(box,issued,c,questions[c['control']],exchange,fixture,guard)
                print('sent and received',i+1,flush=True)
            need(proc.wait(timeout=170)==0, 'physical run failed')
        finally:
            if proc.poll() is None:
                (spool/'STOP').touch()
                (root/'STOP').touch(exist_ok=True)
                proc.wait(timeout=180)
    raw = (root/'sim.log').read_bytes().lower()
    need(not any(bad in raw for bad in (b'qacc',b'warning:',b'nan detected',b'error:',b'traceback')),
         'physical warning')
    guard()
    return collect(ctx,phase,store,root,issuer)


def publish(ctx,phase,store,root,issuer):
    doc,report = collect(ctx,phase,store,root,issuer)
    seal = dict(evidence=digest(doc),report=digest(report))
    need(read(root/'complete')==seal,'service not closed')
    raw = (canonical(doc)+'\n').encode('ascii')
    need(not any(x in raw for x in (b'@',b'D:/',b'/data/',b'GPU-',b'.bin',b'raw.json',b'generated_ids')), 'private data')
    with (HERE/('live-'+phase+'.json.gz')).open('xb') as dst:
        dst.write(gzip.compress(raw,mtime=0))
    save(HERE/('live-'+phase+'.seal.json'),seal)
    need(a.check(ctx,phase)==report,'different published result')
    return report
