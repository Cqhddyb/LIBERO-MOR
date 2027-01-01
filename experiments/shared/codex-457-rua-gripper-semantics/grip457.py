"""Admission and private-source alignment. Never step the simulator here."""
import os
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
D456 = HERE.parent/'codex-456-rua-physical-motor'
sys.path[:0] = [str(D456),str(ROOT/'scripts')]
import physical456 as prev
import vla_diag_rua_grip_mapping as grip
from physical456 import a, canonical, digest, need, read, save, sha, source

VERSION = 'recorded-gripper-projection-v1'
MODULES = ('models/grippers/panda_gripper.py','robots/manipulator.py','robots/single_arm.py')


def stack():
    from importlib.metadata import distribution
    package = distribution('robosuite')
    need(package.version=='1.4.1','wrong gripper stack')
    return {k:source(Path(package.locate_file('robosuite/'+k))) for k in MODULES}


def key(start,commands):
    need(a.valid(start) and a.valid(commands),'wrong physical identity')
    return digest([start,commands])


def roster():
    s,rows = prev.frozen()
    tx = read(D456/'recorded.json')
    need(digest(tx)==prev.PRIOR and len(rows)==5 and s['id']=='438-00','wrong panel')
    prev.recount(rows,tx)
    start = digest(s['screen']['start'])
    need(all(u['motion']['start']==start for _,_,_,u in rows),'different physical reset')
    return s,rows,start


def bytes_in(store,s,row):
    m,j,h,u = row
    f = store/j['key']
    need(f.resolve(strict=True)==f and canonical(prev.inspect(f,s,j,h))==canonical(u),'physical source changed')
    b = (f/'applied.bin').read_bytes()
    need(len(b)==280*28 and sha(b)==u['motion']['commands'],'wrong original commands')
    return np.frombuffer(b,'<f4').reshape(280,7)


def build(store):
    need(store.resolve(strict=True)==store and store.is_dir() and not store.is_relative_to(ROOT)
         and not (store/'STOP').exists(),'bad permanent root')
    s,rows,start = roster()
    entries,owners,tapes = [],{},{}
    for i,(_,_,_,u) in enumerate(rows):
        owners.setdefault(key(start,u['motion']['commands']),['source',i])
    for i,row in enumerate(rows):
        m,j,h,u = row
        tape = bytes_in(store,s,row)
        for mode in grip.MODES:
            modified = grip.transform(tape,mode)
            report = grip.verify(tape,modified,mode)
            ident = key(start,report['commands'])
            target = owners.setdefault(ident,['treatment',len(entries)])
            entries.append(dict(index=i,model=m,role=j['role'],witness=digest(u),key=ident,owner=target,change=report))
            if target[0]=='treatment':
                need(tapes.setdefault(ident,modified.tobytes())==modified.tobytes(),'conflicting controls')
    code = [Path(__file__).resolve(),Path(grip.__file__),Path(prev.__file__),prev.OLD/'evidence446.py',
            prev.OLD/'native446.py',Path(a.run.__file__),Path(a.run.rt.__file__)]
    plan = dict(version=VERSION,host=a.host.host_pin(),sources={p.relative_to(ROOT).as_posix():source(p) for p in code},
                stack=stack(),reference=prev.PRIOR,start=start,steps=280,hz=20,wall_ns=a.task.WALL_NS,
                entries=entries,unique_treatments=list(tapes))
    return plan,tapes


def verify(plan):
    s,rows,start = roster()
    need(plan['version']==VERSION and plan['reference']==prev.PRIOR and plan['host']==a.host.host_pin() and
         all(source(ROOT/name)==v for name,v in plan['sources'].items()) and plan['start']==start and
         (plan['steps'],plan['hz'],plan['wall_ns'])==(280,20,a.task.WALL_NS),'protocol mismatch')
    owners,unique = {},[]
    for i,(_,_,_,u) in enumerate(rows):
        owners.setdefault(key(start,u['motion']['commands']),['source',i])
    need(len(plan['entries'])==len(rows)*3,'incomplete assignments')
    for n,entry in enumerate(plan['entries']):
        i,k = divmod(n,3)
        mode = grip.MODES[k]
        m,j,h,u = rows[i]
        c = entry['change']
        need((entry['index'],entry['model'],entry['role'],entry['witness'])==(i,m,j['role'],digest(u)) and
             c['source']==u['motion']['commands'] and c['mode']==mode and c['rows']==280 and
             a.valid(c['grip']) and a.valid(c['axes']) and c['axes']==plan['entries'][3*i]['change']['axes'],
             'assignment drift')
        for field in ('bytes_changed','numeric','direction'):
            tick,first = c[field]['ticks'],c[field]['first']
            need(type(tick) is int and 0<=tick<=280 and (first is None if not tick else type(first) is int and
                 1<=first<=281-tick),'wrong change count')
        need(c['direction']['ticks']<=c['numeric']['ticks']<=c['bytes_changed']['ticks'] and
             (mode!='sign' or c['direction']['ticks']==0),'invalid direction changes')
        ident = key(start,c['commands'])
        if ident not in owners:
            unique.append(ident)
        need(entry['key']==ident and entry['owner']==owners.setdefault(ident,['treatment',n]),'reissued control')
    need(unique==plan['unique_treatments'],'wrong physical denominator')
    return s,rows


def fresh(store,plan):
    paths = [store/('batch-'+digest(plan))]
    paths.extend(store/k for k in plan['unique_treatments'])
    need(store.resolve(strict=True)==store and not store.is_relative_to(ROOT) and not (store/'STOP').exists()
         and not any(os.path.lexists(path) for path in paths),'spent treatment, batch or stop')


def describe(plan):
    verify(plan)
    print('Frozen start: 1; source episodes: 5; requested cells: 15; different new tapes:',len(plan['unique_treatments']))
    for mode in grip.MODES:
        chosen = [e['change'] for e in plan['entries'] if e['change']['mode']==mode]
        print(mode,{k:sum(c[k]['ticks'] for c in chosen) for k in ('bytes_changed','numeric','direction')})
    print('plan',digest(plan))


if __name__=='__main__':
    describe(read(HERE/'plan.json'))
