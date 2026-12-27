"""Build the held-state challenge without saved renders, robot action tapes or a model."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
SOURCE = HERE.parent/'codex-118-rua-release-or-retain'
sys.path[:0] = [str(SOURCE),str(HERE.parent/'codex-116-rua-live-takeover')]
import peer116 as runner
from peer116 import encode, live, need, pc, sensor, sha, wire
import infer118 as ui
import jaw_controls as jaw
from vla_diag_rua_intent import discriminates

MOTIONS = '10edd7e50b1ad0c23c66292e2fdc3c6cdb5922788f7427fa3db248b4ab0af6e7'
EXAM = '80a3b886d95455b0adac5b3581d35b6a5b6bee56f26d1d9c64a48f0b3115018e'


def pinned(path,digest):
    raw = path.read_bytes().replace(b'\r\n',b'\n')
    need(sha(raw)==digest,'unexpected '+path.name)
    return json.loads(raw)


def source():
    states = pinned(SOURCE/'motions.json',MOTIONS)['states']
    exam = pinned(SOURCE/'inputs.json',EXAM)
    need(len(states)==len(exam['tables'])==6 and exam['code']==ui.code() and len(exam['jobs'])==24,
         'changed questions')
    cases = []
    for s,t in zip(states,exam['tables'],strict=True):
        case, = [x for x in runner.PLAN if x.key==s['parent']]
        need(case.fault and case.interface=='alias' and t['parent']==case.key and discriminates(t['table']),
             'no opposing control')
        cases.append(case)
    return states,exam,cases


def make_tools(root,starts):
    cal = jaw.v.load_receipt()
    direction = jaw.verify_robot()
    pins = live.source_pins()
    for name in ('frames','estimates','skills','packets'):
        (root/name).mkdir()
    result = []
    for i in sorted(starts):
        observed = jaw.v.cameras.capture(root/'frames',i)
        need(observed==cal[i], 'calibrated capture drift')
        visual = jaw.v.infer(jaw.v.payload(root/'frames',observed))
        filename = f'vision{i}.json'
        live.save(root/'estimates'/filename,visual)
        corrected = jaw.fixed(jaw.base(),observed,root/'estimates',root/'frames',direction)
        need(sha(encode(corrected))==pins[i],'corrected skill estimate drift')
        live.save(root/'skills'/filename,corrected)
        result.append(dict(init=i,calibration=sha(encode(observed)),vision=sha(encode(visual)),jaw=pins[i]))
    live.save(root/'tools.json',result)


def control_check(state,log):
    expected = [dict(start=a,limit=b,end=b,reason='completed',remaining=280-b,returned=True,can_act=True)
                for a,b in ((0,140),(140,240))]
    need(all(log==dict(prefix=j['proof']['prefix'],target_mask=3,grants=expected,captures=6,requests=6)
             for j in state['jobs'].values()),'different physical prefix, capture or authority')


def question(job,packet):
    original = ui.pack(packet,job['intent'],job['first'])
    q,text,rgb = ui.unpack(original)
    need(q==job['query'] and sha(original)==job['request'] and live.rgb_pins(rgb)==job['rgb'] and
         sha(text.encode())==job['prompt'],'packet or prompt drift')
    # Never send state ids, source schedule, action-order metadata, labels, or physical diagnostics.
    return dict(text=text,rgb=json.loads(packet)['rgb'])


def capture(root,index,case,state,plans):
    import mujoco as mj
    folder = root/f'prefix-{index}'
    folder.mkdir()
    with (folder/'episode.bddl').open('xb') as f:
        f.write(case.trial.scene.compile(case.init,case.goal)[1].encode())
    # Restore the registered starting opportunity, not an agent's autonomous routing performance.
    choices = (wire.OPTIONS[0][case.item],wire.OPTIONS[1]['pr'.index(case.goal[1])])
    def fixed(packet):
        stage,_,_ = wire.unpack(packet)
        need(stage in (0,1),'unexpected planner call')
        return dict(choice=choices[stage],query=sha(packet),vector=None)
    env = pc.smoke.handover(case.trial,folder,None)
    try:
        model = env.sim.model._model
        model.vis.quality.offsamples = 0
        with mj.Renderer(model,height=256,width=256) as renderer:
            raw,log = runner.rollout(case,env,plans,fixed,folder,renderer,capture_handover=True)
    finally:
        env.close()
    control_check(state,log)
    need(sha(raw)==state['query'],'different decision packet')
    with (root/'packets'/(state['query']+'.bin')).open('xb') as f:
        f.write(raw)
    live.save(folder/'verified.json',log)


def export(root,n):
    states,exam,cases = source()
    checks = []
    for i,s in enumerate(states[:n]):
        log = json.loads((root/f'prefix-{i}'/'verified.json').read_bytes())
        control_check(s,log)
        checks.append(log)
    jobs = [j for j in exam['jobs'] if j['index']<n]
    need(len(jobs)==4*n,'unbalanced questions')
    rows = []
    for j in jobs:
        packet = (root/'packets'/(j['query']+'.bin')).read_bytes()
        rows.append(encode(question(j,packet)))
    need(len(set(rows))==len(rows),'repeated question')
    material = b''.join(r+b'\n' for r in rows)
    doc = dict(source=EXAM,tools=json.loads((root/'tools.json').read_bytes()),states=n,prefixes=checks,
               questions=[sha(r) for r in rows],jsonl=sha(material),new_model_calls=0,full_episodes=0)
    with (root/f'questions-{n}.jsonl').open('xb') as f:
        f.write(material)
    live.save(root/f'rebuild-{n}.json',doc)
    print('verified states',n,'questions',len(rows),'receipt',sha(encode(doc)+b'\n'))


def run(root,stop):
    need(os.environ.get('CUDA_VISIBLE_DEVICES')=='' and stop in (1,6),'offline CPU only')
    states,_,cases = source()
    starts = {c.init for c in cases}
    need(starts=={0,1},'unexpected layout')
    if stop==1:
        root.mkdir(parents=True)
    else:
        need((root/'rebuild-1.json').is_file(),'inspect first handover before continuation')
    session = root/f'stage-{stop}'
    session.mkdir()
    need(live.configure(session)==live.prior()['stack'],'stack mismatch')
    sensor.software_device()
    if stop==1:
        make_tools(root,starts)
    plans = {i:live.programs(root/'skills'/f'vision{i}.json',live.source_pins()[i]) for i in starts}
    for i in range(0 if stop==1 else 1,stop):
        capture(root,i,cases[i],states[i],plans[cases[i].init])
        print('verified handover',i,flush=True)
    export(root,stop)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('--stop',type=int,choices=(1,6),required=True)
    args = p.parse_args()
    run(args.root.resolve(),args.stop)
