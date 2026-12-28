"""Four persistent physics peers, one trusted coordinator and a stateless opening fixture.

Run only on Linux with a verified private 139 bank. There is no network, model
or fallback path. The internal Python pipes connect trusted evaluator processes,
never an external policy. Only JSON with public text and RGB goes to the fixture.
"""
from __future__ import annotations

import argparse
import base64
from concurrent.futures import ThreadPoolExecutor
import json
import multiprocessing as mp
import os
from pathlib import Path
import subprocess
import sys
from time import monotonic_ns

import numpy as np

from plan229 import (LIMIT, PINS, WORKER, bank, base, encode, fleet, forecast, locked,
                     need, packet, prompt, r, sha, skill)
from vla_diag_rua_replies import Question, ReplyBatch

MENU = ('RETRACT', 'RETRY')


def receive(conn):
    need(conn.poll(180), 'peer timed out; do not retry')
    return conn.recv()


def run_fixture(text, rgb):
    need(len(rgb) == 2*256*256*3, 'missing public image')
    data = encode(dict(text=text, rgb=base64.b64encode(rgb).decode('ascii'))) + b'\n'
    out = subprocess.run([sys.executable, '-B', '-I', '-S', str(WORKER), 'opening'], input=data,
                         stdout=subprocess.PIPE, timeout=30, check=True).stdout
    need(len(out) < 256 and len(out.splitlines()) == 1, 'invalid worker response')
    result = json.loads(out)
    need(set(result) == {'question','answer'} and result['answer'] in MENU, 'wrong fixture response')
    return result


def motion(env, renderer, job, tapes, slot, episode, link, origin):
    states, requested, commands, views, writers = [], [], [], [], []
    obs = env.env._get_observations()
    branch = 0
    clock = r.Clock()

    def step(u):
        nonlocal obs
        n = len(states)
        need(u.tobytes() == tapes[branch][n].tobytes(), 'command transport changed')
        requested.append(u.copy())
        applied = base.live.actuate(u, n+1, job['fault'])
        commands.append(applied.copy())
        obs, _, _, _ = env.env.step(applied.copy())
        base.pc.check_sim_healthy(env)
        states.append(r.state(env))
        return obs

    frames = r.Frames(lambda cam:base.sensor.observe(env,cam,renderer)['color'], lambda t,c,p,x:x,
                      version=fleet.VERSION, permissions={'public':base.CAMS})
    host = r.CommandWindow('fixed placement', obs, step, budget=280, wall_ns=LIMIT, frames=frames, clock=clock)
    for tick in range(0,281,20):
        need(host.tick == len(states) == tick, 'tick drift')
        if tick in (0,140,240,280):
            before = r.state(env)
            read = host.read_final if tick == 280 else host.read
            pair = []
            for cam in base.CAMS:
                image = read(cam, frame=tick, profile='public')
                data = image.tobytes()
                image ^= 255
                need(read(cam, frame=tick, profile='public').tobytes() == data, 'mutated cached frame')
                pair.append(data)
            fingers = obs['robot0_gripper_qpos']
            opening = float(np.clip((fingers[0]-fingers[1])/.08, 0., 1.))
            view = dict(rgb=[sha(buf) for buf in pair], opening=opening)
            views.append(view)
            need(r.state(env) == before and view == forecast(job['index'])['views'][len(views)-1],
                 'camera, aperture or state drift')
            if tick == 280:
                break
        if tick == 240:
            need(all([base.command_hash(commands[:k]),sha(encode(states[:k]))] == job['prefixes'][str(k)]
                     for k in (140,220,240)) and host.availability()['can_issue'], 'not the registered hand-back')
            text = prompt(opening)
            question = packet(text, view['rgb'])
            waiting = monotonic_ns()
            link.send((os.getpid(), slot, episode, clock.first, waiting, text, b''.join(pair)))
            target, key, answer = receive(link)
            resumed = monotonic_ns()
            need(target == episode and key == question and answer in MENU and host.tick == 240
                 and r.state(env) == before and host.availability()['can_issue'], 'stale or late continuation')
            branch = int(answer == 'RETRY')
        writer = 'direct' if branch and tick == 240 else 'skill'
        ticket = host.issue(writer, 20, frame=tick)
        receipt = host.submit(ticket, tapes[branch][tick:tick+20].tolist())
        need(receipt == host.status(ticket) == dict(writer=writer,start=tick,requested=20,status='completed',
             acknowledged=20,executed=20,wall_reached=False), 'expired or uncertain action')
        writers.append(writer[0].upper())
    grants = host.grants
    need(not host.availability()['can_issue'] and host.tick == 280 and len(states) == 280 and
         all(g == dict(start=g['end']-20,limit=g['end'],end=g['end'],reason='completed',remaining=280-g['end'],
                       returned=True,physical_can_act=g['end']<280) for g in grants), 'incomplete hand-back')
    trace = dict(views=views, packet=question, decision=answer, writers=''.join(writers),
                 returned=[g['end'] for g in grants], **r.prefix(requested,commands,states,280))
    need(encode(trace) == encode(forecast(job['index'])), 'serial reference mismatch')
    return dict(episode=episode, slot=slot, trace=trace, camera_ns=frames.wait_ns,
                ns=dict(start=clock.first-origin,waiting=waiting-origin,resumed=resumed-origin,finish=clock.last-origin),
                sensors=dict(requests=frames.requests, captures=frames.captures, hits=frames.hits))


def simulator(folder, source, slot, link, origin):
    folder.mkdir()
    need(skill.configure(folder) == skill.prior()['stack'], 'unregistered physics stack')
    base.sensor.software_device()
    skill.jaw.verify_robot()
    import mujoco as mj
    link.send((slot,os.getpid()))
    while True:
        request = receive(link)
        if request is None:
            break
        item, mode = request
        i = item['branch']
        job = dict(bank.reference()[0][i],index=i)
        ep = fleet.run_key(item['key'],mode)
        path = folder/ep
        path.mkdir()
        skill.save(path/'attempt.json',dict(episode=ep,item=item,mode=mode))
        tapes = base.actions(source,i)
        t = skill.trial(job['init'],job['route'])
        skill.admission.task_file(t.scene,t.init,t.goal,path)
        env = base.pc.smoke.handover_from(t,path,None,base.room.PROOF)
        try:
            model = env.sim.model._model
            model.vis.quality.offsamples = 0
            with mj.Renderer(model,height=256,width=256) as renderer:
                row = motion(env,renderer,job,tapes,slot,ep,link,origin)
        finally:
            env.close()
        skill.save(path/'motion.json',row)
        link.send(row)
    link.close()


def reject(fn, *args, **kwargs):
    try:
        fn(*args,**kwargs)
    except ValueError:
        return True
    raise ValueError('invalid ticket accepted; stop before writing')


def exchange(items, peers, previous, origin, pool):
    """Only this host owns the callback tickets. Reverse *delivery*, not inference."""
    mode = 'fleet' if len(items) == 4 else 'serial'
    need(len(items) in (1,4), 'unregistered number of instances')
    for item, (link, process) in zip(items,peers,strict=True):
        need(process.is_alive(), 'missing slot')
        link.send((item,mode))
    requests, questions = [], []
    for slot,(item,(link,process)) in enumerate(zip(items,peers,strict=True)):
        pid,robot,ep,start,waiting,text,rgb = receive(link)
        ref = forecast(item['branch'])
        expected = ref['views'][2]
        need(pid == process.pid and robot == slot and ep == fleet.run_key(item['key'],mode)
             and origin < start < waiting < monotonic_ns() and text == prompt(expected['opening']), 'wrong active slot')
        bank.check_rgb(rgb,expected['rgb'])
        requests.append((text,rgb,start,waiting))
        questions.append(Question(str(slot),ep,240,'release',ref['packet'],MENU,start+LIMIT))
    batch = ReplyBatch(questions)
    calls = []
    for q,ticket,(text,rgb,start,waiting) in zip(questions,batch.tickets,requests,strict=True):
        when = monotonic_ns()
        calls.append((q,ticket,when,pool.submit(run_fixture,text,rgb)))
    deliveries = {}
    for slot in reversed(range(len(items))):
        question, ticket, submitted, future = calls[slot]
        result = future.result(timeout=40)
        need(result['question'] == question.packet, 'response to a different packet')
        sent = questions[slot]
        guard = dict(cross=False,prior=None)
        if mode == 'fleet':
            guard['cross'] = reject(batch.receive,ticket,sent=questions[(slot+1)%4],answer=result['answer'])
        if slot in previous:
            old_ticket, old = previous[slot]
            reject(batch.receive,old_ticket,sent=old,answer=result['answer'])
            reject(batch.receive,ticket,sent=old,answer=result['answer'])
            guard['prior'] = old.episode
        batch.receive(ticket,sent=sent,answer=result['answer'])
        link, process = peers[slot]
        need(process.is_alive() and not link.poll(), 'slot no longer waiting')
        delivery = batch.take(ticket,current=questions[slot])
        need(delivery.status == 'accepted' and delivery.question == question, 'unavailable callback')
        guard['spent'] = reject(batch.take,ticket,current=question)
        previous[slot] = (ticket,question)
        when = monotonic_ns()
        need(when < question.deadline_ns, 'expired before dispatch')
        link.send((question.episode,question.packet,delivery.answer))
        deliveries[slot] = (guard,submitted,when,delivery.answer)
    rows = []
    for slot,(link,_) in enumerate(peers):
        row = receive(link)
        guard,submitted,sent,answer = deliveries[slot]
        need(row['episode'] == questions[slot].episode and row['trace']['decision'] == answer and
             (row['ns']['start']+origin,row['ns']['waiting']+origin) == requests[slot][2:], 'unmatched execution')
        row['guard'] = guard
        row['ns'].update(submitted=submitted-origin,sent=sent-origin)
        rows.append(row)
    return rows


def execute(path, source, plan):
    ctx = mp.get_context('spawn')
    peers, previous = [], {}
    ledger = dict(plan=fleet.pin(plan),waves=[])
    origin = monotonic_ns()
    try:
        for slot in range(4):
            parent, child = ctx.Pipe()
            process = ctx.Process(target=simulator,args=(path/str(slot),source,slot,child,origin))
            process.start()
            child.close()
            peers.append((parent,process))
        need(len({p.pid for _,p in peers}) == 4 and
             all(receive(conn) == (i,p.pid) for i,(conn,p) in enumerate(peers)), 'four distinct peers required')
        with ThreadPoolExecutor(max_workers=4) as pool:
            for spec in plan['waves']:
                idx = spec['index']
                wave = dict(index=idx)
                for mode in (('serial','fleet') if idx%2 == 0 else ('fleet','serial')):
                    if mode == 'serial':
                        rows = [exchange([s],peers[:1],previous,origin,pool)[0] for s in spec['slots']]
                    else:
                        rows = exchange(spec['slots'],peers,previous,origin,pool)
                    wave[mode] = rows
                    skill.save(path/f'{idx}-{mode}.json',rows)
                    print(idx,mode,len(rows),fleet.pin(rows),flush=True)
                ledger['waves'].append(wave)
                partial = dict(plan,waves=plan['waves'][:len(ledger['waves'])])
                fleet.score(partial,dict(ledger,plan=fleet.pin(partial)))
        for conn,_ in peers:
            conn.send(None)
        for _,p in peers:
            p.join(30)
            need(p.exitcode == 0, 'unclean simulator shutdown')
    finally:
        for conn,p in peers:
            conn.close()
            if p.is_alive():
                p.terminate()
                p.join(10)
    fleet.score(plan,ledger)
    skill.save(path/'ledger.json',ledger)
    print('VERIFIED',fleet.pin(ledger),flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path)
    parser.add_argument('--bank',type=Path,required=True)
    parser.add_argument('--pilot-pin',help='Canonical digest of the accepted pilot ledger; enables transfer')
    args = parser.parse_args()
    root = args.root.resolve()
    phase = 'transfer' if args.pilot_pin is not None else 'pilot'
    plan = locked(phase)
    need(sys.platform == 'linux' and os.environ.get('CUDA_VISIBLE_DEVICES') == '' and
         os.environ.get('LIBGL_ALWAYS_SOFTWARE') == '1' and os.environ.get('GALLIUM_DRIVER') == 'llvmpipe',
         'software renderer only')
    skill.verify_files(True)
    if phase == 'pilot':
        root.mkdir()
    else:
        need({p.name for p in root.iterdir()} == {'pilot'}, 'missing pilot or transfer already attempted')
        pilot = fleet.read(root/'pilot'/'ledger.json')
        need(fleet.pin(pilot) == args.pilot_pin and fleet.score(locked('pilot'),pilot)['paired'] == 8,
             'unverified pilot')
    work = root/phase
    work.mkdir()
    skill.save(work/'lock.json',dict(plan=PINS[phase], pilot=args.pilot_pin))
    execute(work,args.bank.resolve(),plan)


if __name__ == '__main__':
    main()
