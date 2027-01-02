"""Prove the precise interrupted frontier; never call the router or evaluate success here."""
import argparse
import os
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import physical501 as live
from physical501 import bank, HERE, ROOT, canonical, digest, fit, need, read, save, sha, source, task, v

PILOT = 'e3b0e65e728ffd877e2aefcb307623bcc0ea592050e66e8872c4575d6efeabbc'
GRID = '4186166db10eb5eee48ce7100f95dbadbb001762b8632aa21325704052364f0c'
MISSING = '18639c9cbe725a5dcd001da0d266851934e3172832388a258a70314f0cb77a1e'
PART = {'issued.spent','screen.json','front.bin','input.bddl','order.json'}
FULL = PART|{'primary.pid','primary.json','applied.bin'}
CLOSED = FULL|{'replay.pid','replay.spent','verified.json'}


def partition(p):
    keys = [k for j in p['jobs'] for k in bank.keyset(j)]
    need(digest(p)==GRID and len(set(keys))==len(keys)==192 and p['jobs'][5]['key']==MISSING and
         bank.jobs(p,'pilot')==p['jobs'][:16] and bank.jobs(p,'rest')==p['jobs'][16:], 'changed interrupted grid')
    return ['replay']*5+['unknown']+['unused']*58


def contents(path):
    files = list(path.iterdir())
    need(all(x.is_file() and x.resolve(strict=True)==x for x in files),'unexpected file type')
    return {x.name for x in files}


def owners(roots,j,stage):
    keys = bank.keyset(j)
    flags = dict(unknown=2,replay=2,unused=0,verified=3)
    for i,k in enumerate(keys):
        observed = [r for r in roots if os.path.lexists(r/k)]
        need(observed==(roots[:1] if i<flags[stage] else []),'duplicate, missing or unknown key')
        if observed:
            x = observed[0]/k
            need(x.is_dir() and x.resolve(strict=True)==x,'incorrect directory')
            if i:
                need(contents(x)=={'owner'} and read(x/'owner')==j['key'],'bad world or verification link')


def inspect(data,roots,train,j,stage):
    owners(roots,j,stage)
    if stage=='unused':
        return None,None
    folder = roots[0]/j['key']
    need(contents(folder)==dict(unknown=PART,replay=FULL,verified=CLOSED)[stage],'unexpected frontier')
    d,doc,refs = data
    screen = read(folder/'screen.json')
    front = (folder/'front.bin').read_bytes()
    q = task.generate(j['index'],2*j['slot'])[0]
    need(read(folder/'issued.spent')==j and sha((folder/'input.bddl').read_bytes())==j['bddl']==q['bddl'] and
         digest(screen)==j['screen'] and sha(front)==j['front']==screen['rgb']['agentview'] and
         len(front)==fit.learner.SIZE,'missing source binding')
    comp = read(folder/'order.json')
    c = live.products(train,front)
    packet = digest([j['weights'],sha(q['instruction'].encode()),j['front']])
    expected = fit.score(d['actors'][j['model']]['labels'],doc['gram'],c,fit.learner.requested(q['instruction']))
    need(canonical(comp)==canonical(dict(packet=packet,answer=expected)),'unverified decision')
    projection = dict(screen=digest(screen),packet=packet,answer=expected,cross=c)
    if stage=='unknown':
        return digest(projection),projection
    unit = read(folder/'primary.json')
    m = unit['motion']
    tape = (folder/'applied.bin').read_bytes()
    slot = int(expected['side']!=j['first_sign'])
    need(all(canonical(unit[k])==canonical(val) for k,val in projection.items()) and
         type(read(folder/'primary.pid')) is int and canonical(unit['grants'])==canonical(bank.EVENTS) and
         unit['acks']==digest([dict(start=t,end=t+1,remaining=279-t,writer='skill') for t in range(280)]) and
         len(tape)==280*28 and sha(tape)==m['commands'] and
         canonical(m)==canonical(dict(refs[j['index']][slot],key=j['key'])),'unfinished or changed primary')
    if stage=='replay':
        return digest(unit),unit
    token = dict(motion=digest(m),commands=m['commands'])
    full = read(folder/'verified.json')
    need(read(folder/'replay.spent')==token and read(folder/'primary.pid')!=read(folder/'replay.pid') and
         set(full)==set(unit)|{'replayed','replay_ns'} and full['replayed']==token['motion'] and
         type(full['replay_ns']) is int and 0<full['replay_ns']<task.WALL_NS and
         all(canonical(full[k])==canonical(val) for k,val in unit.items()),'missing replay')
    return digest(unit),full


def interrupted(p,roots):
    partition(p)
    root = roots[0]/('batch-'+PILOT)
    need([r for r in roots if os.path.lexists(r/root.name)]==roots[:1] and root.resolve(strict=True)==root and
         digest(read(root/'issued.spent'))==PILOT==digest(read(HERE/'pilot.release.json')) and
         sorted([x.name if x.is_file() else x.name.split('-')[0] for x in root.iterdir()])==['issued.spent','worker']
         and not any(os.path.lexists(HERE/n) for n in ('pilot.json.gz','pilot.seal.json','rest.release.json',
                     'rest.json.gz','rest.seal.json')),'unexpected closure or work')


def verify(p,data,roots):
    interrupted(p,roots)
    train = live.material(data,roots)
    rows = []
    for j,status in zip(p['jobs'],partition(p),strict=True):
        pin,_ = inspect(data,roots,train,j,status)
        rows.append(dict(ids=bank.keyset(j),primary=pin,state=status))
    return dict(grid=GRID,permit=PILOT,slots=rows,complete_score=None)


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--roots',type=Path,required=True)
    cli.add_argument('--record',action='store_true')
    args = cli.parse_args()
    p,data = bank.locked()
    result = verify(p,data,v.inventory(args.roots))
    path = HERE/'interruption.json'
    if args.record:
        save(path,result)
    need(read(path)==result,'frontier mismatch')
    print('5 complete writes without replay; 1 unknown outcome; 58 never issued',digest(result))
