"""Audit a sealed motor tape whose original replay stopped before reading it.

Never launches an actor or modifies the first batch. The failed receipt stays
failed. --check is offline; any separately authorized audit is one-shot.
"""
import argparse
from hashlib import sha256
from pathlib import Path
import subprocess
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import motor_transfer339 as m
from motor_transfer339 import gate, read, save, encode, pin, require, paths, digest

SPEC = '8b4165dba7482b84ea49bd5e2b619aa384c6a2b22009bd936f93d5a81d6412f0'
PREFIX = 'a7551b0ab3f8f4c985ce7aa669e9f45def318b436954c4049ff4f0cb2e953969'
SUFFIX = 'c6d9dc237b404b9badad67cf8ceb690d5ecbb804c90bbcfe99ff2372a3106b25'
ERROR = '4b578697d5286d00941bc662ebed352923a67ef7abd30a0dba3aa989db596068'
TAG = '130r1C'
KEY = '6a72f5bc081c1f83b7a799c1b84afa71ef38d02378e8a4e1d2ed6b87a426be6e'
FILES = dict(tape='7bc845011aeb8ba8e751c92bfb91e0461f2ec26bc5e314b1ac16c3b54f1059ce',
             result='382714a49549c4544b2162e87744cb985c88ad130c2747e4edda14664faa2780',
             wire='fa3cf398106edc60f82aa48d353ab5ba7d3724a17b7208bacf63f99a062c812f')


def sha(path):
    require(path.resolve(strict=True)==path and path.is_file(), 'missing or indirect file')
    return sha256(path.read_bytes()).hexdigest()


def contract():
    spec = m.contract()
    require(pin(spec)==SPEC and pin(spec['jobs'][14:])==SUFFIX, 'changed enrollment')
    j = spec['jobs'][13]
    require(j['key']==KEY and j['id']==TAG, 'wrong cutoff')
    return dict(schema='post-stop-action-audit-v1', original=SPEC, prefix=PREFIX, stopped_at=KEY,
                original_replay_error=ERROR, files=FILES, suffix=SUFFIX, code=digest(Path(__file__)))


def inspect_online(unit, j):
    src = unit/'online'
    start, result, wire = (read(src/(n+'.json')) for n in ('start','result','wire'))
    m.check_initial(j['request'],start)
    m.oc.audit_arm(j['registration'],wire)
    tape = np.load(src/'tape.npy',allow_pickle=False)
    commands = [v for call in wire['rows'] for v in call['applied']]
    positions = read(src/'positions.json')
    require(tape.shape==(280,7) and tape.dtype.str=='<f4' and np.isfinite(tape).all() and
            np.abs(tape).max()<=1 and sha256(tape.tobytes()).hexdigest()==result['physical']['commands_sha256'] and
            commands==[sha256(x.tobytes()).hexdigest() for x in tape] and pin(commands)==result['action_trace'] and
            sha256(np.asarray(positions,dtype='<f8').tobytes()).hexdigest()==result['ee_sha256'] and
            encode(m.live.offsets(positions))==encode(read(src/'dy.json')) and
            wire['key']==j['key'] and wire['rows'][0]['packet']==start['packet'], 'unbound online record')
    return start,result


def check(root):
    plan = contract()
    allowed = {'.json','.npy','.spent','.bddl','.log'}
    files = {p.relative_to(root).as_posix():sha(p) for p in root.rglob('*') if p.suffix in allowed and p.is_file()}
    require(len(files)==306 and pin(files)==PREFIX and pin(read(root/'reserved.json'))==SPEC, 'prefix changed')
    require(sha(root.with_suffix('.log'))=='0ed8ace5193fd67433ce498c9934be1c0d7ef6a9f1d07d401927a69f52668e54' and
            sha(root.with_suffix('.err'))=='1d65859c64738a8890bc965ab9b1b08c9c94ce4439cbd49094b501c0e35324de',
            'changed initial exit')
    jobs = m.tickets()
    lines = [j['id']+' '+p+' closed' for j in jobs[:14] for p in ('online','replay')]
    require(root.with_suffix('.log').read_text().splitlines()==lines[:-1] and
            {p.name for p in root.iterdir() if p.is_dir()}=={j['id'] for j in jobs[:14]} and
            {p.stem for p in root.glob('*.spent')}=={j['key'] for j in jobs[:14]}, 'wrong stop boundary')
    for i,j in enumerate(jobs[:14]):
        unit = root/j['id']
        require(read(unit/'issued.json')==j and read(root/(j['key']+'.spent'))==
                dict(key=j['key'],plan=pin(j['registration']),arm=j['arm']), 'wrong reservation')
        initial,result = inspect_online(unit,j)
        if i<13:
            start,row = gate.collect(root,j)
            m.inspect(j,row)
            require(encode(start)==encode(initial) and encode(result)==encode(read(unit/'replay/result.json')) and
                    sha(unit/'online/positions.json')==sha(unit/'replay/positions.json'), 'unverified previous pair')
    unit = root/TAG
    failed = unit/'replay'
    require(sha(unit/'replay.log')==ERROR and read(failed/'entered.json')==dict(key=KEY,phase='replay') and
            read(failed/'checks.json')==dict(state=initial['reset'],checks=dict(stable=True,historical=True,
                predicates=True,state_equal=True)) and len(list((failed/'numba').rglob('*.nbi')))==5 and
            not any((failed/name).exists() for name in ('start.json','positions.json','result.json')),
            'unexpected failed replay evidence')
    require(all(sha(unit/'online'/n)==FILES[n.split('.')[0]] for n in ('wire.json','tape.npy','result.json')),
            'wrong stored commands')
    return plan


def location(root):
    return root.with_name(root.name+'-audit14')


def perform(root, token):
    out = location(root)
    require(pin(check(root))==token and read(out/'reservation.json')==contract(), 'unauthorized audit')
    src = root/TAG/'online'
    work = out/'physics'
    work.mkdir(exist_ok=False)
    # The original verifier reads only these three inputs from a sibling directory.
    copy = out/'online'
    copy.mkdir(exist_ok=False)
    for n in ('tape.npy','positions.json','result.json'):
        with (copy/n).open('xb') as f:
            f.write((src/n).read_bytes())
        require(sha(copy/n)==sha(src/n), 'copy drift')
    task = m.motor.design()['requests'][TAG[:4]]
    with gate.render(work,task) as (initial, env, _renderer, _raw, _front):
        m.check_initial(TAG[:4],initial)
        require(encode(initial)==encode(read(src/'start.json')), 'different first packet')
        save(work/'start.json',initial)
        import vla_diag_atlas_session as sim
        trial = sim.Trial(task['scene'],task['layout'],task['goal'])
        require(pin(trial.prompt)==task['instruction'], 'different task')
        result = m.live.acquisition.replay(work,env,sim,trial)
        require(encode(m.live.offsets(read(work/'positions.json')))==encode(read(src/'dy.json')), 'changed hand')
    save(work/'result.json',result)


def collect(root):
    out = location(root)
    spec = check(root)
    require(read(out/'reservation.json')==spec and read(out/'exit.json')==dict(audit=pin(spec),exit=0),
            'unclosed audit')
    work,src = out/'physics',root/TAG/'online'
    require(all(sha(out/'online'/n)==sha(src/n) for n in ('tape.npy','positions.json','result.json')) and
            all(sha(work/n)==sha(src/n) for n in ('start.json','result.json','positions.json')),
            'audit evidence mismatch')
    row = dict(id=TAG,start=pin(read(work/'start.json')),choice=read(src/'choice.json'),wire=read(src/'wire.json'),
               camera_ns=read(src/'charges.json'),events=read(src/'events.json'),dy=read(src/'dy.json'),
               online=read(src/'result.json'),replay=pin(read(work/'result.json')))
    m.inspect(m.tickets()[13],row)
    return row,dict(audit=pin(spec),earlier_replay='rejected_before_tape_read',original=SPEC,
                    evidence=PREFIX,trial=TAG,key=KEY,row=pin(row),source=FILES,replay=row['replay'],
                    handover=row['start'],ticks=280,actor_calls=0,score=None)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    modes = cli.add_mutually_exclusive_group(required=True)
    for command in ('check','audit','collect','child'):
        modes.add_argument('--'+command,type=Path,help=argparse.SUPPRESS if command=='child' else None)
    cli.add_argument('--pin')
    args = cli.parse_args()
    root = (args.check or args.audit or args.collect or args.child).resolve(strict=True)
    out = location(root)
    spec = check(root)
    if args.check:
        paths.environment(out/'physics')
        require(not out.exists(), 'already reserved')
        print(pin(spec), '13 closed; 1 stopped before tape; 50 untouched')
        return
    require(args.pin==pin(spec), 'different audit plan')
    if args.child:
        perform(root,args.pin)
        return
    if args.audit:
        require(sys.flags.isolated and sys.flags.dont_write_bytecode and sys.platform=='win32' and
                sys.version.split()[0]==m.reset.PROFILE['python'], 'wrong renderer profile')
        env = paths.environment(out/'physics')
        out.mkdir(mode=0o700,exist_ok=False)
        save(out/'reservation.json',spec)
        with (out/'process.log').open('xb') as log:
            subprocess.run([sys.executable,'-B','-I',str(Path(__file__).resolve()),'--child',str(root),'--pin',args.pin],
                           check=True,timeout=360,env=env,stdout=log,stderr=subprocess.STDOUT)
        save(out/'exit.json',dict(audit=args.pin,exit=0))
    _,report = collect(root)
    if args.audit:
        save(out/'audit.json',report)
    require(encode(read(out/'audit.json'))==encode(report), 'audit report mismatch')
    print(pin(report), 'one supplemental verification, no new online trajectory')


if __name__=='__main__':
    main()
