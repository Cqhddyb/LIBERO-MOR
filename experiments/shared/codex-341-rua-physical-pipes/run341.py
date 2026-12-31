"""Acquisition only. Never use to verify an existing run or restart a reserved panel."""
import argparse
import gzip
from hashlib import sha256
from pathlib import Path
import secrets
import subprocess
import sys

import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parent))
import read341 as audit
from read341 import HERE, TEXT, SCHEMA, q, one, oc, pin, encode, require, read
import source341
import open_pipes333 as pipes
import run338 as ref
from run338 import base, acquisition, events, offsets, fb
from train339 import reset, paths, save, digest, handover


def contract():
    acquisition.contract()
    code = [Path(m.__file__) for m in (q,q.train,q.roster,q.prior,q.vision,base,audit,audit.old,audit.old.old,
            source341,one,one.pc,pipes,pipes.wire,ref,fb,acquisition,reset,paths,sys.modules['paired333'])]
    code += [HERE/'worker341.py',Path(__file__)]
    return dict(schema=SCHEMA, jobs=audit.tickets(), motion=q.prior.FIT, visual=q.FIT,
                starts=list(audit.SEALS),code={p.name:digest(p) for p in code})


def weights(source,training):
    models, fit = q.roster.parameters(source)
    require(pin(fit)==q.prior.FIT, 'changed motion fit')
    return models,q.learner(training)


def export(root,models,brain):
    shared = {'basis':base.basis()}
    for g,(coef,grip) in models.items():
        shared.update({g:coef, g+'_grip':grip, g+'_sign':base.sign(models[g])})
    for role in ('skill','upper'):
        with (root/(role+'.npz')).open('xb') as out:
            np.savez(out,**(shared if role=='skill' else dict(shared,centers=brain.sums)))


def worker(root,role):
    path = root/(role+'.npz')
    return [sys.executable,'-B','-I',str(HERE/'worker341.py'),role,str(path),sha256(path.read_bytes()).hexdigest()]


def proposals(calls,models,distances,dy):
    """The evaluator independently reconstructs BOTH proposals from the measured offsets."""
    for field,goal in (('upper','ar' if distances[1]<distances[0] else 'ap'),('skill','ap')):
        params = models[goal]
        for row in calls:
            t = row['tick']
            block = base.propose(params,t)
            if 140<=t<=200:
                block[:,1] += base.correction(t,dy[(t-140)//10],base.sign(params))
            require(oc._fingerprints(block.clip(-1,1).astype('<f4'))==row[field], 'unaudited proposal')


def online(work,job,start,env,renderer,raw,sim,trial,models,brain):
    root = work.parent.parent
    nonce = secrets.token_hex(32)
    episode = pin([job['key'],pin(start),nonce])
    src = source341.Source(episode,env,renderer,raw,sim,trial)
    try:
        tape,wire,record = one.execute_pipes(root,job['registration'],job['arm'],trial.prompt,episode,src,
                                            worker(root,'upper'),worker(root,'skill'))
    except (oc.Interrupted,pipes.BadExit) as exc:
        save(work/'interrupted.json',exc.record)
        raise
    with (work/'tape.npy').open('xb') as out:
        np.save(out,tape,allow_pickle=False)
    save(work/'positions.json',src.positions)
    distances,dy = brain.distances(src.front),offsets(src.positions)
    report = dict(id=job['id'],start=pin(start),nonce=nonce,wire=wire,record=record,
                  events=events(src.rec),dy=dy,distances=distances)
    save(work/'arm.json',report)
    physical = src.finish(tape,record)
    proposals(wire['rows'],models,distances,dy)
    return fb.evidence(physical,src.states,src.positions,tape)


def child(root,source,training,spec,tag,phase):
    job, = (j for j in spec['jobs'] if j['id']==tag)
    unit = root/tag
    require(read(root/'reserved.json')==spec and read(unit/'issued.json')==job, 'not reserved')
    work = unit/phase
    work.mkdir(exist_ok=False)
    save(work/'entered.json',dict(key=job['key'],phase=phase))
    if phase=='online':
        models,brain = weights(source,training)
    else:
        require((root/(job['key']+'.spent')).is_file() and (unit/'online/result.json').is_file(), 'not completed')
    key = tag[:3]
    v = q.schedule()[key]
    with handover(work,key) as (start,env,renderer,initial,_):
        require(encode(start)==encode(q.frozen()['starts'][key]), 'unqualified handover')
        save(work/'start.json',start)
        import vla_diag_atlas_session as sim
        trial = sim.Trial(v['scene'],v['layout'],v['goal'])
        require(trial.prompt==TEXT,'wrong task')
        if phase=='online':
            result = online(work,job,start,env,renderer,initial,sim,trial,models,brain)
        else:
            result = acquisition.replay(work,env,sim,trial)
            require(offsets(read(work/'positions.json'))==read(unit/'online/arm.json')['dy'], 'changed feedback')
    save(work/'result.json',result)


def collect(root,job):
    unit = root/job['id']
    require(read(root/(job['key']+'.spent'))==dict(key=job['key'],arm=job['arm'],plan=pin(job['registration'])),
            'not spent')
    a,b = unit/'online',unit/'replay'
    row = dict(read(a/'arm.json'),online=read(a/'result.json'),replay=pin(read(b/'result.json')))
    require(row['start']==pin(read(a/'start.json'))==pin(read(b/'start.json')), 'not matched')
    audit.inspect(job,row)
    return row


def measure(root,source,training,spec,params):
    root.mkdir(mode=0o700,exist_ok=False)
    save(root/'reserved.json',spec)
    export(root,*params)
    doc = dict(schema=SCHEMA,jobs=pin(spec['jobs']),trials=[])
    for job in spec['jobs']:
        tag = job['id']
        unit = root/tag
        unit.mkdir(exist_ok=False)
        save(unit/'issued.json',job)
        for phase in ('online','replay'):
            with (unit/(phase+'.log')).open('xb') as log:
                subprocess.run([sys.executable,'-B','-I',str(HERE/'run341.py'),'--child',str(root),
                                '--ticket',tag,'--phase',phase,'--pin',pin(spec),'--source',str(source),
                                '--training',str(training)],env=paths.environment(unit/phase),stdout=log,
                               stderr=subprocess.STDOUT,timeout=360,check=True)
            print(tag,phase,'closed',flush=True)
        doc['trials'].append(collect(root,job))
        if len(doc['trials'])%4==0:
            group,reg = doc['trials'][-4:],job['registration']
            save(root/(tag[:3]+'-prefix.json'),audit.prefix_report(group,reg))
            data = audit.bundle(reg,group)
            one.verify(data,pin(reg),pin(data))
    card = audit.verify(doc,pin(doc))
    with (root/'physical.json.gz').open('xb') as out:
        out.write(gzip.compress(encode(doc)+b'\n',mtime=0))
    save(root/'card.json',card)
    print('closed both',pin(doc),flush=True)


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument('--check',type=Path,help='no simulator; future private path only')
    mode.add_argument('--measure',type=Path)
    mode.add_argument('--child',type=Path,help=argparse.SUPPRESS)
    cli.add_argument('--ticket')
    cli.add_argument('--phase',choices=('online','replay'))
    cli.add_argument('--pin')
    cli.add_argument('--source',type=Path,required=True)
    cli.add_argument('--training',type=Path,required=True)
    args = cli.parse_args()
    spec = contract()
    source,training = args.source.resolve(),args.training.resolve()
    require(sys.platform=='win32' and sys.version.split()[0]==reset.PROFILE['python'] and
            sys.flags.isolated and sys.flags.dont_write_bytecode, 'wrong runtime')
    if args.check or args.measure:
        root = (args.check or args.measure).resolve()
        ref.check_paths(root,spec)
        params = weights(source,training)
        if args.check:
            print('offline only',pin(spec),pin(spec['jobs']))
        else:
            require(pin(spec)==args.pin,'unregistered acquisition')
            measure(root,source,training,spec,params)
    else:
        require(pin(spec)==args.pin and args.ticket and args.phase,'missing ticket')
        child(args.child.resolve(),source,training,spec,args.ticket,args.phase)
