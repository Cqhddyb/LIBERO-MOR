"""Bounded visual worker in a separate process. Never restore or overwrite a trial."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import json
import os
from pathlib import Path
import subprocess as sp
import time

import numpy as np

import review218 as audit
from review218 import api, encode, need, panel, pin, read, ref, save, sha, task, worker
import reference218 as build
import vla_diag_atlas_rgbd as camera


def prepare(paths,trials):
    docs = audit.references()[0]
    library = {}
    for trial in trials:
        i,g = trial['start'],trial['goal']
        if (i,g) in library:
            continue
        directory = paths[int(i>=2)]/str(i)
        source = docs[i]
        need(encode(read(directory/'group.json'))==encode(source),'wrong private evidence')
        tapes = {}
        for b,arm in zip(ref.BRANCHES,source['arms'][2*g:2*g+2],strict=True):
            folder = directory/arm['key']
            need(encode(read(folder/'verified.json'))==encode(arm),'wrong trajectory')
            tape = build.engine.load(folder,arm['motion']['prefixes'][-1][1])
            need(all(sha(tape[:n].tobytes())==digest for n,digest,_ in arm['motion']['prefixes']),
                 'different command stream')
            tape.setflags(write=False)
            tapes[b] = tape
        need(tapes['keep'][:150].tobytes()==tapes['flush'][:150].tobytes() and
             tapes['keep'][150].tobytes()!=tapes['flush'][150].tobytes(),'first response not matched')
        library[i,g] = tapes
    return library


@contextmanager
def supervisor(args):
    folder = args.worker_dir.resolve(strict=True)
    expected = audit.locked()['worker']['sources']
    need({f.name for f in folder.iterdir()}==set(expected) and
         all(not (folder/k).is_symlink() and sha((folder/k).read_bytes())==v for k,v in expected.items()),
         'unverified worker environment')
    env = {k:os.environ[k] for k in ('PATH','HOME','LANG') if k in os.environ}
    env.update(PYTHONPATH=str(args.dependencies.resolve(strict=True)),CUDA_VISIBLE_DEVICES='',HF_HUB_OFFLINE='1',
               TRANSFORMERS_OFFLINE='1',PYTHONNOUSERSITE='1',PYTHONDONTWRITEBYTECODE='1',HF_HUB_DISABLE_TELEMETRY='1',
               OMP_NUM_THREADS='8',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='8',TOKENIZERS_PARALLELISM='false')
    p = sp.Popen([str(args.worker_python.absolute()),'-B','-u','infer218.py',str(args.weights.resolve(strict=True)),
                  'result'],cwd=folder,env=env,stdin=sp.PIPE,stdout=sp.PIPE)
    out = folder/'result'
    try:
        deadline = time.monotonic()+240
        while not (out/'calls.jsonl').exists():
            need(p.poll() is None and time.monotonic()<deadline,'worker not ready')
            time.sleep(.2)
        check = read(out/'gate.json')
        audit.gate(check)
        with ThreadPoolExecutor(max_workers=1) as io:
            def transact(data):
                need(p.stdin.write(data+b'\n')==len(data)+1,'incomplete send')
                p.stdin.flush()
                line = p.stdout.readline(4097)
                need(0<len(line)<=4096 and line.endswith(b'\n'),'unconfirmed reply')
                ans = json.loads(line)
                need(encode(ans)+b'\n'==line,'malformed reply')
                return ans

            def bounded(data,budget):
                try:
                    return io.submit(transact,data).result(timeout=budget/1e9)
                except BaseException:
                    if p.poll() is None:
                        p.kill()
                    raise
            yield check,bounded,out/'calls.jsonl'
        p.stdin.close()
        need(p.wait(timeout=60)==0 and not p.stdout.read(1),'bad worker termination')
    finally:
        if p.poll() is None:
            p.kill()
            p.wait(timeout=30)


def execute(m,raw,screen,trial,skills,renderer,folder,exchange,prior):
    goal = trial['goal']
    obj,sign = panel.slide.GOALS[goal]
    geoms = dict(target_geoms=[k for k,v in enumerate(m.geom) if v==obj],
                 left_geoms=[k for k,v in m.finger.items() if v==1],right_geoms=[k for k,v in m.finger.items() if v==2])
    states,actions,signals,contacts,prefixes = [],[],[],[],[]
    pair = []
    source = audit.references()[0][trial['start']]['arms'][2*goal:2*goal+2]
    first = source[0]['motion']

    def advance(u):
        need(u.dtype==np.float32 and u.shape==(7,),'wrong action')
        obs,_,_,_ = m.env.env.step(u.copy())
        states.append(m.state())
        actions.append(u.copy())
        signals.append(m.signals())
        centre = m.d.xpos[m.ids[obj]]
        contacts.append(task.geometry.from_mujoco(m.d,centre=centre.tolist(),dz=float(centre[2]-m.origin[obj,2]),
                                                  direction=sign,**geoms))
        if len(states) in ref.old.CUTS:
            prefixes.append([len(states),sha(np.stack(actions).astype('<f4').tobytes()),pin(states)])
        return obs

    def capture(name):
        from OpenGL import GL
        import mujoco as mj
        need(len(states)==api.CUT and name==api.RGB[len(pair)] and states[-1]==m.state() and
             prefixes==first['prefixes'][:1] and signals==first['signals'][:api.CUT] and
             contacts==first['contacts'][:api.CUT],'bad camera timing or prefix')
        need(b'llvmpipe' in (GL.glGetString(GL.GL_RENDERER) or b''),'not software EGL')
        opt = mj.MjvOption()
        opt.geomgroup[:] = 0
        opt.geomgroup[1] = 1
        opt.sitegroup[:] = 0
        renderer.update_scene(m.d,camera=name,scene_option=opt)
        image = renderer.render().copy()
        need(image.std()>1 and states[-1]==m.state(),'empty image or mutation during capture')
        pair.append(image.tobytes())
        return image

    def decide(data,budget):
        q,wire,_ = api.packet(panel.question(trial['want']),pair)
        need(wire==data and q not in prior and len(states)==150,'changed, duplicate or mistimed input')
        prior.add(q)
        with (folder/'views.rgb').open('xb') as f:
            f.write(b''.join(pair))
        save(folder.parent/(q+'.sent'),dict(key=trial['key'],packet=sha(data)))
        return exchange(data,budget)

    h = api.play(trial['key'],trial['want'],raw,advance,capture,decide,skills)
    chosen = source[ref.BRANCHES.index(h['branch'])]['motion']
    physical = dict(reset=screen['reset'],prefixes=prefixes,signals=signals,contacts=contacts,
                    sim_us=round(float(m.d.time-m.time)*1e6))
    need(encode(physical)==encode({k:v for k,v in chosen.items() if k!='origins'}) and
         np.stack(actions).astype('<f4').tobytes()==skills[h['branch']].tobytes(),'live trajectory diverged')
    return dict(key=trial['key'],reset=physical['reset'],motion=pin(physical),host=h,sim_us=physical['sim_us'])


def run(a):
    plan = audit.locked()
    pilot = a.phase=='pilot'
    need((pilot and audit.PILOT is None) or (not pilot and a.pilot_pin==audit.PILOT and a.pilot_pin),
         'phase not open')
    batches = [] if pilot else [read(ref.HERE/'live-pilot.json.gz',audit.PILOT)]
    if batches:
        audit.card(batches,True)
    prior = {r['host']['question'] for b in batches for r in b['rows']}
    trials = plan[a.phase]
    library = prepare((a.pilot_control,a.rest_control),trials)
    build.syntax()
    root = a.work
    root.mkdir()
    save(root/'assignment.json',dict(plan=pin(plan),phase=a.phase))
    build.setup(root/'stack')
    camera.software_device()
    import mujoco
    rows = []
    with supervisor(a) as (gate,exchange,records):
        if batches:
            need(audit.gate(batches[0]['gate'])==audit.gate(gate),'worker changed')
        for trial in trials:
            i,g,w = trial['start'],trial['goal'],trial['want']
            folder = root/trial['key']
            folder.mkdir()
            save(folder/'attempt.json',trial)
            with build.open_scene(folder,*ref.job(i,g,'keep')) as (m,raw,screen):
                need(encode(screen)==encode(audit.references()[0][i]['screen']),'reset changed')
                with mujoco.Renderer(m.m,height=256,width=256) as renderer:
                    row = execute(m,raw,screen,trial,library[i,g],renderer,folder,exchange,prior)
            calls = records.read_bytes().splitlines()
            need(len(calls)==len(rows)+1,'wrong call count')
            row['call'] = json.loads(calls[-1])
            need(encode(row['call'])==calls[-1],'malformed call')
            audit.validate(trial,row)
            if w:
                need(rows[-1]['host']['views']==row['host']['views'],'goal changed the image')
            save(folder/'live.json',row)
            rows.append(row)
            print('confirmed',len(rows),i,g,w,flush=True)
    need(records.read_bytes()==b''.join(encode(r['call'])+b'\n' for r in rows) and
         len(list(root.glob('*.sent')))==len(rows)==len(trials),'unresolved calls')
    batch = dict(plan=pin(plan),phase=a.phase,rows=rows,gate=gate)
    summary = audit.card(batches+[batch],pilot)
    save(root/'batch.json',batch)
    save(root/'complete.json',summary)
    print('verified',len(rows),pin(summary),flush=True)


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    for field in ('work','worker-dir','worker-python','weights','dependencies','pilot-control','rest-control'):
        ap.add_argument('--'+field,type=Path,required=True)
    ap.add_argument('--phase',choices=('pilot','rest'),required=True)
    ap.add_argument('--pilot-pin')
    ap.parse_args()
    raise RuntimeError('218 live roster closed; see review218.py')
