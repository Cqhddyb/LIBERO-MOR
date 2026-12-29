"""Execute one registered SmolVLA complement group. No grant is included in this repository."""
import argparse
import gc
import os
from pathlib import Path
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import schedule258 as s
import pilot257 as p
from pilot257 import cam, cpu, gate, reset, sim, worker, need, pin, encode, read, write, np

PLAN = '9b10c5be2823feb5cd1982afd32f8a234fba0d170c11735428501dbbf1b3e58a'
ROOT = s.HERE.parents[2]


def locked(pilot, full):
    prior = cam.locked(pilot)
    records = gate.verify(full, s.FULL)
    plan = s.assemble(prior, records)
    need(pin(plan) == PLAN == pin(read(s.HERE/'plan.json')) and plan['identity'] == p.IDENTITY,
         'unregistered plan')
    return records, plan


def assignment(plan, part):
    need(pin(plan) == PLAN, 'unregistered plan')
    profile = worker.validate(s.prior.read('worker-b.json', s.WORKER))
    return dict(s.block(plan, part), worker=profile, device=worker.HW, kind='atlas-complement-v1')


def trial(record, ticket):
    t = record['task']
    cls = p.LowTrial if record['layer'] == 'low' else sim.Trial
    obj = cls(t['scene_id'], t['init'], t['goal'])
    compiled, text = obj.scene.compile(t['init'], t['goal'])
    need(obj.prompt == t['instruction'] and encode(compiled) == encode(t) and list(obj.scene.objects) == record['objects']
         and p.digest(text.encode()) == t['bddl_sha256'] and obj.key(**p.IDENTITY, budget=p.N) == ticket['key']
         and t['request_id'] == ticket['request'] and ticket['kit'] == s.FULL, 'different native trial')
    return obj


def preflight(records, plan):
    grants = []
    for j in s.PARTS:
        job = assignment(plan, j)
        for t in job['tickets']:
            trial(records[t['request']], t)
        grants.append(pin(job))
    need(len(set(grants)) == 20, 'repeated group')
    return dict(plan=pin(plan), grants=pin(grants), groups=len(grants), protected=12, requests=398, score=None)


def handover(full, rec, ticket, obj, egl):
    t = rec['task']
    path = full/f"{ticket['slot']:04d}"/'episode.bddl'
    seed = t['seed']
    reset.seed(seed)
    env = p.make_deterministic_env(str(path), use_camera=egl is not None, gpu_id=0 if egl is None else egl)
    try:
        state = reset.observe(env, obj.scene, seed)
        actual = dict(bddl=p.digest(path.read_bytes()), seed=seed, trace=state['trace'], end=state['end'])
        need(reset.passed(state) and env.env.parsed_problem['goal_state'] == t['predicates'] and
             all(rec['expected'][k] == v for k,v in actual.items()), 'changed initial conditions')
        if egl is not None:
            need(env.sim.model._model.vis.quality.offsamples == 0, 'unexpected sampling')
            actual['rgb'] = {v:cam.view_hash(env.sim.render(width=256,height=256,camera_name=v)) for v in gate.CAMERAS}
            need(gate.admit(rec,actual) == obj.prompt, 'camera handover')
        return env, actual
    except BaseException:
        env.close()
        raise


def playback(a, records, job):
    need(os.environ['CUDA_VISIBLE_DEVICES'] == '' and 'MUJOCO_EGL_DEVICE_ID' not in os.environ
         and not any(k.startswith('ATLAS_') for k in os.environ), 'CPU required')
    chosen = [t for t in job['tickets'] if t['slot'] == a.slot]
    need(len(chosen) == 1 and pin(read(a.output/'assignment.json')) == pin(job), 'wrong replay grant')
    ticket = chosen[0]
    rec = records[ticket['request']]
    obj = trial(rec, ticket)
    path = a.output/ticket['key']
    need(pin(read(path/'attempt.json')) == pin(ticket), 'wrong attempted key')
    write(path/'replay.lock',ticket)
    tape = np.load(path/'actions.npy',allow_pickle=False)
    need(tape.shape == (560,7) and tape.dtype == np.float32 and np.isfinite(tape).all()
         and np.max(np.abs(tape)) <= 1, 'command format')
    env,_ = handover(a.full, rec, ticket, obj, None)
    try:
        cmds,physics,detail,online = sim.episode(env,obj,p.N,replay=tape)
    finally:
        env.close()
    source = read(path/'primary.json')
    stamps = source['private'].pop('clock')
    result = p.clock_report(stamps,p.N,physics['process']['terminal']['strict_first'])
    need(online is None and len(detail['states']) == p.N and tape.tobytes() == cmds.tobytes()
         and pin(physics) == pin(source['physical']) and pin(source['private']) == pin(detail)
         and pin(result) == pin(source['online']['clock']), 'physical or clock drift')
    write(path/'replay.json',dict(key=ticket['key'],digest=pin(physics)))


def issue(a, rec, ticket, egl, client):
    obj = trial(rec, ticket)
    path = a.output/ticket['key']
    path.mkdir()
    write(path/'attempt.json', ticket)
    env,actual = handover(a.full, rec, ticket, obj, egl)
    try:
        wrapper = p.Transport(client,rec)
        tape,physics,detail,online = sim.episode(env,obj,p.N,client=wrapper)
        transport = wrapper.verify(tape)
    finally:
        env.close()
        del env
        gc.collect()
    with (path/'actions.npy').open('xb') as f:
        np.save(f,tape,allow_pickle=False)
    write(path/'primary.json',dict(physical=physics, private=detail, online=online))
    hidden = {k:v for k,v in os.environ.items() if not k.startswith('ATLAS_') and
              k not in ('MUJOCO_EGL_DEVICE_ID','MUJOCO_GL','PYOPENGL_PLATFORM')}
    hidden['CUDA_VISIBLE_DEVICES'] = ''
    subprocess.run([sys.executable,'-B','-S',str(Path(__file__).resolve()),str(a.pilot),str(a.full),
                    '--replay','--slot',str(ticket['slot']),'--part',str(a.part),'--release',a.release],
                   check=True, env=hidden, timeout=260)
    need(read(path/'replay.json') == dict(key=ticket['key'],digest=pin(physics)), 'CPU replay disagreement')
    ms = online.pop('worker_ms')
    need(len(ms) == 56 and min(ms) > 0 and np.isfinite(ms).all(), 'invalid query latency')
    online['worker_ms_p50_p95'] = np.percentile(ms,[50,95]).tolist()
    result = dict(key=ticket['key'], goal=obj.goal, condition='clean', physical=physics,
                  online=online, replay=pin(physics), effect=None)
    row = dict(ticket=ticket, actual=actual, transport=transport, result=result)
    flags = p.breadth.checked_trial(obj,result,p.N,p.IDENTITY)
    p.components.validate_events(obj,p.N,result,p.H,flags)
    s.check(rec,row,ticket,p.H)
    write(path/'receipt.json',row)
    return row


def release(job, part, grant, requested):
    need(type(part) is int and part in s.PARTS and job['part'] == part and job['plan'] == PLAN
         and pin(job) == requested and grant.is_file() and not grant.is_symlink()
         and grant.read_bytes() == encode(job)+b'\n', 'missing or different group authorization')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('pilot',type=Path)
    parser.add_argument('full',type=Path)
    group = parser.add_mutually_exclusive_group(required=True)
    for name in ('validate','run','replay'):
        group.add_argument('--'+name,action='store_true')
    group.add_argument('--check',type=Path)
    parser.add_argument('--gpu',type=int)
    parser.add_argument('--part',type=int,choices=s.PARTS)
    parser.add_argument('--slot',type=int)
    for name in ('device','dependencies','worker-python','release'):
        parser.add_argument('--'+name)
    a = parser.parse_args()
    a.pilot, a.full = a.pilot.resolve(strict=True), a.full.resolve(strict=True)
    records, plan = locked(a.pilot, a.full)
    if a.validate:
        return preflight(records,plan)
    job = assignment(plan, a.part)
    if a.check:
        return s.recount(records,plan,a.part,read(a.check))
    tag = f'part-{a.part:02d}'
    a.output = ROOT/tag
    release(job, a.part, ROOT/(tag+'.grant'), a.release)
    if a.replay:
        playback(a,records,job)
        return None
    need(a.slot is None and a.gpu is not None and all((a.device,a.worker_python,a.dependencies))
         and os.environ.get('CUDA_VISIBLE_DEVICES') == '' and os.environ['HF_HUB_OFFLINE'] == '1'
         and os.environ['TRANSFORMERS_OFFLINE'] == '1', 'invalid worker setup')
    worker.check_launcher(a.worker_python)
    a.output.mkdir(mode=0o700)
    write(a.output/'assignment.json',job)
    need(reset.configure(a.output) == cpu.STACK,'wrong simulation stack')
    rows = []
    with cam.exclusive_device(a.gpu) as egl:
        worker.device(a.gpu,a.device)
        with sim.policy_worker(cam.ADAPTER,a.worker_python,a.dependencies) as client:
            profile = worker.warm(client,a.gpu)
            need(cam.check_profile(profile) == job['worker']['profile'],'different policy response')
            write(a.output/'profile.json',profile)
            for t in job['tickets']:
                cam.visible(a.gpu,{client.proc.pid})
                rows.append(issue(a,records[t['request']],t,egl,client))
                cam.visible(a.gpu,{client.proc.pid})
                print('verified slot', t['slot'], flush=True)
        worker.device(a.gpu,a.device)
    summary = s.recount(records,plan,a.part,rows)
    write(a.output/'receipts.json',rows)
    write(a.output/'complete.json',summary)
    return summary


if __name__ == '__main__':
    report = main()
    if report is not None:
        print(encode(report).decode())
