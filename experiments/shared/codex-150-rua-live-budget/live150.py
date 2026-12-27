"""Trusted physics peer. The external worker sees only a question and two public cameras."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
from time import monotonic_ns

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'codex-147-rua-camera-budget'))
import run147 as r
from run147 import bank,command_hash,encode,live,need,pc,room,sensor,sha,skill,WallDeadline
from vla_diag_rua_declaration import DeclarationWindow

VERSION = 'rua-timed-recovery-150-v1'
CAMS = sensor.CAMERAS


def label(slot):
    need(type(slot) is int and slot in range(20),'unregistered slot')
    g,side = divmod(slot,2)
    layout,fault = divmod(g,2)
    i = layout*16+4*max(0,layout-1)+2*fault
    job,alternate = bank.reference()[0][i:i+2]
    need(job['init']==layout and job['fault'] is bool(fault) and job['suffix']=='RETRACT' and
         alternate['suffix']=='RETRY' and job['tools']==alternate['tools'] and job['route']==alternate['route']
         and job['prefixes']==alternate['prefixes'],'not a matched branch')
    case, = [c for c in room.PLAN if c.init==layout and c.fault==bool(fault) and c.goal==job['route']]
    cache = bool((layout+fault+side)%2)
    value = dict(version=VERSION,case=case.key,branch=i,route=job['route'],layout=layout,fault=bool(fault),
                 camera='cache' if cache else 'repeat',limit_ns=r.LIMIT,sources=[job['key'],alternate['key']])
    return dict(slot=slot,key=sha(encode(value)),**value),case


def actions(source,i):
    tapes = []
    for j in (i,i+1):
        bank.digest(source,j)
        job = bank.reference()[0][j]
        tape = np.load(source/f'tree{j//4}'/job['key']/'requests.npy',allow_pickle=False)
        need(tape.shape==(280,7) and tape.dtype==np.float32 and command_hash(tape)==r.reference(j)['requested'],
             'unverified action source')
        tapes.append(tape)
    need(tapes[0][:240].tobytes()==tapes[1][:240].tobytes() and
         np.array_equal(tapes[1][240:260],np.array([[0,0,0,0,0,0,-1]]*20)),'nonidentical start or direct command')
    return tapes


def roll(env,renderer,case,spec,tapes,ask):
    idx = spec['branch']
    job = bank.reference()[0][idx]
    states,commands,reads,calls = [],[],[],[]
    obs = env.env._get_observations()
    branch = 0
    final = decision = None
    history = job['tools'].copy()

    def step(u):
        nonlocal obs
        n = len(states)
        need(u.tobytes()==tapes[branch][n].tobytes(),'command mismatch')
        v = live.actuate(u,n+1,case.fault)
        commands.append(v.copy())
        obs,_,_,_ = env.env.step(v.copy())
        pc.check_sim_healthy(env)
        states.append(r.state(env))
        return obs

    def query(rgb):
        k = len(history)
        fingers = obs['robot0_gripper_qpos']
        opening = float(np.clip((fingers[0]-fingers[1])/.08,0.,1.))
        expected = bank.reference()[1][idx+branch]['views'][k]
        need(expected['rgb']==live.rgb_pins(rgb) and expected['opening']==opening,'not the registered public view')
        packet = live.wire.pack(case.meta(history.copy(),opening),rgb)
        if not host.availability()['wall_ns_left']:
            return None
        start = monotonic_ns()
        if start-clock.first>=r.LIMIT:
            return None
        reply = ask(packet)
        returned = monotonic_ns()
        need(reply['query']==sha(packet) and reply['choice'] in (*live.wire.OPTIONS[k],'INVALID'),'wrong answer')
        if k==2 and reply['choice']=='RETRY':
            need(reply['vector']==[0,0,0,0,0,0,-1],'invalid takeover')
        else:
            need(reply['vector'] is None,'unexpected motion')
        calls.append(dict(stage=k,reply=reply,wait_ns=returned-start,opening=opening,rgb=expected['rgb'],
                          started_ns=start-clock.first,returned_ns=returned-clock.first))
        history.append(reply['choice'])
        return reply['choice']

    frames = r.Frames(lambda c:sensor.observe(env,c,renderer)['color'],r.publish,version=VERSION,
                      permissions={'public':CAMS},cache=spec['camera']=='cache')
    clock = r.Clock()
    host = DeclarationWindow(case.order,obs,step,budget=280,wall_ns=r.LIMIT,frames=frames,clock=clock,
                             cameras=CAMS,profile='public')
    for tick in range(0,280,10):
        before = r.state(env)
        pair = []
        try:
            for j in range(6):
                image = host.read(CAMS[j%2],frame=tick,profile='public')
                if j<2:
                    pair.append(image.copy())
                else:
                    need(np.array_equal(image,pair[j%2]),'fan-out drift')
                reads.append(sha(image.tobytes()))
                image.fill(19)
        except WallDeadline:
            end = 'sensor_expired'
            break
        finally:
            need(r.state(env)==before and host.tick==tick,'read changed simulation')
        if tick==240:
            choice = query(np.stack(pair))
            if not host.availability()['wall_ns_left']:
                end = 'recovery_expired'
                break
            if choice not in ('RETRACT','RETRY'):
                end = 'invalid_recovery'
                break
            decision = choice
            branch = int(choice=='RETRY')
        role = 'direct' if branch and 240<=tick<260 else 'skill'
        try:
            ticket = host.issue(role,10,frame=tick)
        except WallDeadline:
            end = 'issue_expired'
            break
        rec = host.submit(ticket,tapes[branch][tick:tick+10].tolist())
        need(rec==host.status(ticket) and rec['status'] in ('expired','completed') and
             rec['executed']==rec['acknowledged']==host.tick-tick,'motion unconfirmed')
        if rec['wall_reached']:
            end = 'actuation_expired'
            break
    else:
        before = r.state(env)
        token,images = host.begin_declaration(frame=280)
        need(r.state(env)==before and host.tick==280,'terminal read affected state')
        if images is not None:
            answer = query(np.stack([images[c] for c in CAMS]))
            host.finish_declaration(token,answer)
        final = host.declaration_status(token)
        end = 'terminal_'+final['status']
    n = host.tick
    grants = host.grants
    need(len(states)==len(commands)==n and all(v['returned'] and v['reason'] in ('completed','timeout')
         for v in grants),'lost grant')
    return dict(ticks=n,end=end,decision=decision,reference=idx+branch,wall_ns=clock.last-clock.first,final=final,calls=calls,
                prefix=r.prefix(tapes[branch],commands,states,n),direct=n-sum(v['end']-v['start'] for v in grants),
                grants=len(grants),returns=sum(v['returned'] for v in grants),wait_ns=frames.wait_ns,
                requests=frames.requests,captures=frames.captures,hits=frames.hits,received=len(reads),
                views=[h for j,h in enumerate(reads) if j%6<2])


def one(root,source,slot,ask=None):
    spec,case = label(slot)
    folder = root/spec['key']
    if ask is None:
        need(skill.read(folder/'attempt.json')==spec and not (folder/'replay.json').exists(),'unexpected replay')
    else:
        folder.mkdir()
        skill.save(folder/'attempt.json',spec)
        skill.admission.task_file(case.trial.scene,case.init,case.goal,folder)
    tapes = actions(source,spec['branch'])
    env = pc.smoke.handover_from(case.trial,folder,None,room.PROOF)
    try:
        if ask is None:
            primary = skill.read(folder/'primary.json')
            i = primary['reference']
            need(i in (spec['branch'],spec['branch']+1),'unknown action source')
            evidence = r.replay(env,bank.reference()[0][i],tapes[i-spec['branch']],[primary])
            need(evidence['full']==r.reference(i) and evidence['arms'][0]['prefix']==primary['prefix'],
                 'independent replay did not match the actual prefix')
            skill.save(folder/'replay.json',evidence)
            return
        import mujoco as mj
        model = env.sim.model._model
        model.vis.quality.offsamples = 0
        with mj.Renderer(model,height=256,width=256) as renderer:
            primary = roll(env,renderer,case,spec,tapes,ask)
    finally:
        env.close()
    skill.save(folder/'primary.json',primary)
    subprocess.run([sys.executable,'-B',str(Path(__file__).resolve()),str(root),'--source',str(source),
                    '--replay',str(slot)],check=True,timeout=160)
    row = dict(spec=spec,primary=primary,replay=skill.read(folder/'replay.json'))
    skill.save(folder/'receipt.json',row)
    return row


def serve(root,source,phase,pin,channel):
    def send(payload):
        channel.write(payload+b'\n')
        channel.flush()
    def receive():
        line = sys.stdin.buffer.readline(4097)
        need(line.endswith(b'\n') and len(line)<=4096,'interrupted peer')
        value = json.loads(line)
        need(line==encode(value)+b'\n','invalid peer encoding')
        return value
    def ask(packet):
        send(packet)
        return receive()
    if phase=='pilot':
        need(pin is None,'unexpected pilot pin')
        root.mkdir()
    else:
        need(pin and {p.name for p in root.iterdir()}=={'pilot',*(label(i)[0]['key'] for i in range(4))} and
             sha(encode([skill.read(root/label(i)[0]['key']/'receipt.json') for i in range(4)]))==pin,
             'unverified pilot or already attempted')
    marker = root/phase
    marker.mkdir()
    need(skill.configure(marker)==skill.prior()['stack'],'changed stack')
    sensor.software_device()
    skill.jaw.verify_robot()
    slots = range(4) if phase=='pilot' else range(4,20)
    send(encode([label(i)[0] for i in slots]))
    for slot in slots:
        need(encode(receive())==encode(slot),'dispatch mismatch')
        send(encode(one(root,source,slot,ask)))
    need(receive()=='end','unclean shutdown')


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('root',type=Path)
    ap.add_argument('--source',type=Path,required=True)
    ap.add_argument('--pin')
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument('--phase',choices=['pilot','transfer'])
    mode.add_argument('--replay',type=int,choices=range(20))
    a = ap.parse_args()
    skill.verify_files(True)
    if a.replay is not None:
        one(a.root.resolve(),a.source.resolve(),a.replay)
    else:
        with os.fdopen(os.dup(1),'wb') as channel:
            os.dup2(2,1)
            serve(a.root.resolve(),a.source.resolve(),a.phase,a.pin,channel)
