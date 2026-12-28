"""CPU-only paired role publications. Run only in a new, private evaluator directory."""
import argparse
from functools import lru_cache
import os
from pathlib import Path
import subprocess
import sys

import numpy as np

import card247 as card
from card247 import GUARD, HERE, need, pin
sys.path.insert(0,str(card.REF))
import run147 as base
from run147 import Frames, CommandWindow, skill, sensor, bank, sha, pc
from vla_diag_rua_role_frames import RoleFrames

PLAN = '371f1468746bedf75c850c6a72d12d06c08725d90e13b0b0aeb89bd15201ac9e'
ROLES = ('planner','skill')
FRONT, WRIST = sensor.CAMERAS


@lru_cache(None)
def locked():
    plan,old = card.roster()
    need(pin(plan)==PLAN==pin(card.read(HERE/'plan.json')),'unregistered roster')
    for g,(entry,ref) in enumerate(zip(plan,old,strict=True)):
        base.check_pair(g,ref)
        need(base.roster(g)['source']==entry['source'] and entry['branch']==base.roster(g)['branch'],
             'task binding differs')
    return plan,old


def publish(tick,camera,role,rgb):
    need(role in ROLES and camera in sensor.CAMERAS,'unpublished channel')
    if camera==FRONT and tick==140:
        rgb.fill(0)
    elif camera==FRONT and role=='skill':
        rgb[:,:128] = 0
    elif camera==WRIST and role=='planner':
        rgb[:,128:] = 0
    return rgb


def observe(host,g,tick,history):
    """Only trusted evaluator code may inspect both profiles together."""
    read = host.read_final if tick==280 else host.read
    order = ROLES[::-1] if (g+tick//10)%2 else ROLES
    copies = {}
    for role in order+order[::-1]:
        for cam in sensor.CAMERAS:
            image = read(cam,frame=tick,profile=role)
            need(type(image) is np.ndarray and image.dtype==np.uint8 and image.shape==(256,256,3),'wrong frame')
            key = role,cam
            if key in copies:
                need(np.array_equal(image,copies[key]),'reader contamination')
            else:
                copies[key] = image.copy()
            history.append([tick,role,cam,sha(image.tobytes())])
            image.fill(19)
    front,wrist = copies['planner',FRONT],copies['skill',WRIST]
    right,left = copies['skill',FRONT],copies['planner',WRIST]
    need(not right[:,:128].any() and np.array_equal(right[:,128:],front[:,128:]) and
         not left[:,128:].any() and np.array_equal(left[:,:128],wrist[:,:128]) and
         (tick!=140 or not front.any()),'wrong mask or stale image')
    return [sha(x.tobytes()) for x in (front,wrist,right,left)]


def timed(env,renderer,entry,mode,tape):
    g = entry['group']
    i = entry['branch']
    job = bank.reference()[0][i]
    commands,states,views,history = [],[],[],[]
    counts = {'captures':0,'published':0}

    def step(u):
        t = len(states)
        need(u.tobytes()==tape[t].tobytes(),'wrong continuous command')
        applied = base.live.actuate(u,t+1,job['fault'])
        commands.append(applied.copy())
        obs,_,_,_ = env.env.step(applied.copy())
        pc.check_sim_healthy(env)
        states.append(base.state(env))
        return obs

    def capture(cam):
        counts['captures'] += 1
        return sensor.observe(env,cam,renderer)['color']

    def transform(t,c,r,x):
        counts['published'] += 1
        return publish(t,c,r,x)

    need(mode in card.MODES,'unknown service')
    service = Frames if mode=='separate' else RoleFrames
    frames = service(capture,transform,version='atlas-shared-raw-247-v1',
                     permissions={r:sensor.CAMERAS for r in ROLES})
    ref = locked()[1][g]['arms'][0]['views']
    clock = base.Clock()
    initial = env.env._get_observations()
    host = CommandWindow('fixed command route',initial,step,budget=280,wall_ns=GUARD,frames=frames,clock=clock)
    for tick in range(0,281,10):
        before = base.state(env)
        row = observe(host,g,tick,history)
        need(row[:2]==ref[tick//5:tick//5+2] and base.state(env)==before and
             host.tick==len(states)==tick,'sensor or simulator mismatch')
        views.append(row)
        if tick==280:
            break
        ticket = host.issue(base.writer(job,tick),10,frame=tick)
        receipt = host.submit(ticket,tape[tick:tick+10].tolist())
        need(receipt==host.status(ticket) and receipt['status']=='completed' and
             receipt['acknowledged']==receipt['executed']==10 and not receipt['wall_reached'],'unconfirmed motion')
    status = host.availability()
    grants = host.grants
    expected = [t for t in range(0,280,10) if base.writer(job,t)=='skill']
    need(status['wall_ns_left']>0 and not status['can_issue'] and not status['can_submit'] and
         status['physical_ticks_left']==0 and grants==[
             dict(start=t,limit=t+10,end=t+10,reason='completed',remaining=270-t,
                  returned=True,physical_can_act=t<270) for t in expected],'budget or return mismatch')
    need(frames.requests==len(history)==232 and frames.captures==counts['captures'] and
         counts['published']==116 and (mode=='separate' or frames.published==116),'camera callback mismatch')
    return dict(mode=mode,ticket=entry['tickets'][mode],requests=frames.requests,hits=frames.hits,**counts,
                ticks=host.tick,returns=sum(e['returned'] for e in grants),grants=len(grants),
                direct_ticks=280-10*len(grants),prefix=base.prefix(tape,commands,states,280),
                views=views,deliveries=pin(history),wall_ns=clock.last-clock.first,wait_ns=frames.wait_ns)


def inputs(source,g):
    entry = locked()[0][g]
    i = entry['branch']
    job = bank.reference()[0][i]
    bank.digest(source,i)
    tape = np.load(source/f'tree{g}'/job['key']/'requests.npy',allow_pickle=False)
    need(job['key']==entry['source'] and base.command_hash(tape)==base.reference(i)['requested'],'wrong input')
    return job,tape


def execute(root,source,g,child):
    entry,old = [a[g] for a in locked()]
    folder = root/str(g)
    if child:
        need(card.read(folder/'lock.json')==entry and not (folder/'replay').exists(),'unregistered replay')
        arms = card.read(folder/'arms.json')
    else:
        folder.mkdir()
        skill.save(folder/'lock.json',entry)
        arms = []
    job,tape = inputs(source,g)
    t = skill.trial(job['init'],job['route'])
    for mode in (['replay'] if child else entry['order']):
        p = folder/mode
        p.mkdir()
        skill.admission.task_file(t.scene,t.init,t.goal,p)
        env = pc.smoke.handover_from(t,p,None,base.room.PROOF)
        try:
            if child:
                replay = base.replay(env,job,tape,arms)['full']
                card.check(entry,old,dict(group=g,arms=arms,replay=replay))
                skill.save(folder/'replay.json',replay)
                return
            import mujoco as mj
            model = env.sim.model._model
            model.vis.quality.offsamples = 0
            with mj.Renderer(model,height=256,width=256) as renderer:
                row = timed(env,renderer,entry,mode,tape)
            skill.save(p/'measured.json',row)
            need(row['prefix']==base.reference(entry['branch']),'physical mismatch')
            arms.append(row)
        finally:
            env.close()
    skill.save(folder/'arms.json',arms)
    subprocess.run([sys.executable,'-B',str(Path(__file__).resolve()),str(root),'--bank',str(source),
                    '--replay',str(g)],check=True,timeout=150)
    pair = dict(group=g,arms=arms,replay=card.read(folder/'replay.json'))
    card.check(entry,old,pair)
    skill.save(folder/'pair.json',pair)
    print(g,pin(pair),[(a['mode'],a['wall_ns']) for a in arms],flush=True)
    return pair


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('root',type=Path)
    ap.add_argument('--bank',type=Path,required=True)
    choice = ap.add_mutually_exclusive_group(required=True)
    choice.add_argument('--pilot',action='store_true')
    choice.add_argument('--finish',metavar='PILOT_PIN')
    choice.add_argument('--replay',type=int,choices=range(20))
    a = ap.parse_args()
    root,source = a.root.resolve(),a.bank.resolve(strict=True)
    need(os.environ.get('CUDA_VISIBLE_DEVICES')=='' and os.environ.get('LIBGL_ALWAYS_SOFTWARE')=='1',
         'CPU-only software rendering required')
    skill.verify_files(True)
    locked()
    if a.replay is not None:
        return execute(root,source,a.replay,True)
    if a.pilot:
        root.mkdir()
        split,groups = 'pilot',range(4)
    else:
        pilot = card.read(root/'pilot.json')
        need(card.audit('pilot',pilot)['ledger']==a.finish and {p.name for p in root.iterdir()}==
             {'0','1','2','3','pilot','pilot.json'},'unverified development or an earlier attempt')
        split,groups = 'transfer',range(4,20)
    marker = root/split
    marker.mkdir()
    need(skill.configure(marker)==skill.prior()['stack'],'wrong stack')
    sensor.software_device()
    skill.jaw.verify_robot()
    ledger = dict(plan=PLAN,split=split,pairs=[execute(root,source,g,False) for g in groups])
    card.audit(split,ledger)
    skill.save(root/(split+'.json'),ledger)
    print(split,pin(ledger),flush=True)


if __name__=='__main__':
    main()
