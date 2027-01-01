"""Run trusted TEST adapters under a live 20 Hz clock. Synthetic sink only; never a task score."""
import argparse
from concurrent.futures import ThreadPoolExecutor, wait
from contextlib import ExitStack
from pathlib import Path
import struct
import sys
from time import perf_counter_ns as clock, sleep

import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parent))
import vla_diag_rua_preflight as fixture
from vla_diag_pair_host import SHARED, canonical, digest, need, read, save, sha, source, valid
from vla_diag_rua_deadline import CommandWindow
from vla_diag_rua_hybrid import Frames, INPUTS
from vla_diag_rua_open_control import observe

DEMO = SHARED/'codex-428-rua-stream-clock'
N, LIMIT, STEP = fixture.N, fixture.LIMIT, 50_000_000
SPAN = N*STEP
VERSION = 'rua-continuous-sink-v1'
VIEWS = fixture.runtime.sim.VIEWS
START_GRIP = struct.pack('<f',-1.)


def slot(frame,received,h):
    """First permissible write, zero-based. The first acceptance deadline is t=50 ms."""
    need(all(type(x) is int for x in (frame,received,h)) and 0<=frame<N and 1<=h<=20 and N%h==0 and
         frame*STEP<=received<LIMIT,'invalid reply time or horizon')
    first = min(N,max(frame,(received-1)//STEP))
    return first,min(h,N-first)


def decision(packet,upper,skill,h,origin):
    """Only this thread talks to the isolated workers. It cannot read or write the sink."""
    start = clock()
    need(start<origin+SPAN,'no remaining upper call budget')
    block,a = upper(packet,origin+LIMIT)
    who,b,skill_at = 'direct',0,None
    if block is None:
        need(skill is not None,'unexpected delegation')
        now = clock()
        if now>=origin+SPAN:
            who = 'expired'
        else:
            who,skill_at = 'skill',now-origin
            block,b = skill(packet,origin+LIMIT)
    if who!='expired':
        need(type(block) is np.ndarray and block.dtype==np.float32 and block.shape==(h,7) and
             np.isfinite(block).all() and np.abs(block).max()<=1,'invalid block or recursive delegation')
        data = block.astype('<f4',copy=False).tobytes()
    else:
        data = b''
    return data,dict(start_ns=start-origin,upper_ns=a,skill_ns=b,skill_at_ns=skill_at,writer=who,
                     selected=sha(data),ready_ns=clock()-origin)


def live(h,upper,skill):
    sink = fixture.Sink()
    frames = Frames(sink.capture,lambda t,c,p,x:x,version=VERSION,permissions={'rgb':VIEWS})
    raw = sink.state()
    writes,rows = [],[]
    def receive(cmd):
        nonlocal raw
        due = (len(writes)+1)*STEP
        while (remaining:=origin+due-clock())>0:
            sleep(remaining/1e9)
        actual = clock()-origin
        need(due<=actual<due+STEP,'host missed an entire tick; no catch-up or score')
        writes.append(actual)
        raw = sink.write(cmd)
        return raw

    def send(writer,data):
        start,n = host.tick,len(data)//28
        lease = host.issue(writer,n,frame=start)
        receipt = host.submit(lease,np.frombuffer(data,'<f4').reshape(n,7).tolist())
        need(receipt['status']=='completed' and not receipt['wall_reached'] and receipt['executed']==n and
             host.tick==start+n==len(writes) and host.status(lease)==receipt and
             b''.join(sink.samples[start:])==data,'write or permission mismatch')

    with ThreadPoolExecutor(max_workers=1) as pool:
        host = CommandWindow(fixture.TEST,raw,receive,budget=N,wall_ns=LIMIT,frames=frames,clock=clock)
        origin = clock()
        while host.tick<N:
            frame = host.tick
            sampled = clock()-origin
            data = {k:raw[k] for k in INPUTS[2:]}
            for key,name in zip(INPUTS[:2],VIEWS,strict=True):
                data[key] = host.read(name,frame=frame,profile='rgb')
            packet = fixture.runtime.wire(observe(fixture.TEST,data))
            need(clock()<origin+(frame+1)*STEP,'camera or host consumed entire first slot')
            future = pool.submit(decision,packet,upper,skill,h,origin)
            seen = None
            while host.tick<N:
                target = (host.tick+1)*STEP
                if seen is None:
                    done,_ = wait([future],timeout=max(0,(origin+target-clock())/1e9))
                    if done:
                        block,reply = future.result()
                        seen = clock()-origin
                if seen is not None and seen<=target:
                    break
                # A hold is issued by the evaluator, not charged as a policy direct command.
                grip = sink.samples[-1][-4:] if sink.samples else START_GRIP
                send('direct',b'\0'*24+grip)
            if host.tick==N:
                end = clock()-origin
                if seen is None:
                    block,reply = future.result()
                    seen = clock()-origin
            first,n = slot(frame,seen,h)
            need(first==host.tick,'inconsistent availability and action clock')
            applied = block[:28*n]
            if n:
                need(len(applied)==28*n,'unavailable command')
                send(reply['writer'],applied)
                end = clock()-origin
            rows.append(dict(frame=frame,observation_ns=sampled,packet=sha(packet),received_ns=seen,
                             first=first,applied=sha(applied),count=n,**reply))
        drained = clock()-origin
    need(sink.captured==[(r['frame'],k) for r in rows for k in VIEWS] and
         frames.hits==0 and frames.requests==frames.captures==2*len(rows),'not one pair per observation')
    grants = host.grants
    camera = dict(samples=frames.captures,service_ns=frames.wait_ns,
                  reused_packet_images=2*sum(r['writer']=='skill' for r in rows))
    return dict(rows=rows,grants=grants,camera=camera,writes_ns=writes,loop_ns=end,drained_ns=drained,
                commands=sha(b''.join(sink.samples))),sink.samples


def fixture_reply(number,frame):
    if number in (1,4,5):
        return 'skill',struct.pack('<7f',(frame+1)/512.,0,0,0,0,0,.625)*20
    return 'direct',b''.join(struct.pack('<7f',0,0,i/64.,0,0,0,-.375) for i in range(20))


def audit(trace,h,has_skill,*,demo=False,samples=None):
    """Recount deadlines by enumeration, not by trusting the slot calculation or controller."""
    need(type(h) is int and 1<=h<=20 and N%h==0 and (not demo or h==20),'invalid chunk')
    rows,writes = trace['rows'],trace['writes_ns']
    need(rows and len(writes)==N and all(type(t) is int and (i+1)*STEP<=t<(i+2)*STEP for i,t in enumerate(writes))
         and writes[-1]<=trace['loop_ns']<=trace['drained_ns']<LIMIT,'invalid receiver clock')
    cursor,grip = 0,START_GRIP
    owners,grants,commands,ages = [],[],[],[]
    concurrent,clipped,late,delegations = 0,0,0,0
    for i,r in enumerate(rows,1):
        frame,seen = r['frame'],r['received_ns']
        need(all(type(r[k]) is int for k in ('frame','observation_ns','start_ns','ready_ns','received_ns',
             'upper_ns','skill_ns','first','count')) and frame==cursor<N and
             (writes[frame-1] if frame else 0)<=r['observation_ns']<=r['start_ns']<SPAN and
             r['start_ns']+r['upper_ns']+r['skill_ns']<=r['ready_ns']<=seen<=trace['drained_ns'] and
             r['upper_ns']>0 and r['skill_ns']>=0 and r['packet']==fixture.expected_packet(frame),
             'invalid input, clock or binding')
        writer = r['writer']
        need(writer in ('direct','skill','expired') and (writer=='direct' or has_skill) and valid(r['selected']),
             'unrecognized or unauthorized actor')
        if writer=='skill':
            delegations += 1
            need(type(r['skill_at_ns']) is int and r['start_ns']+r['upper_ns']<=r['skill_at_ns']<SPAN and
                 r['skill_ns']>0 and r['skill_at_ns']+r['skill_ns']<=r['ready_ns'],'invalid skill clock')
        else:
            need(r['skill_at_ns'] is None and r['skill_ns']==0,'unaccounted skill request')
        if writer=='expired':
            need(r['ready_ns']>=SPAN and r['selected']==sha(b''),'late delegation was issued')
        while cursor<N and (cursor+1)*STEP<seen:
            owners.append('hold')
            commands.append(b'\0'*24+grip)
            concurrent += writes[cursor]<r['ready_ns']
            cursor += 1
        n = min(h,N-cursor)
        need(r['first']==cursor and r['count']==n and (not n or writer!='expired'),'bad deadline or grant length')
        clipped += 0<n<h
        late += n==0
        if demo:
            expected,block = fixture_reply(i,frame)
            need(writer==expected and sha(block)==r['selected'],'demo proposal differs')
            applied = block[:n*28]
        else:
            need(samples is not None,'external preflight needs the actual sink')
            applied = b''.join(samples[cursor:cursor+n])
        need(sha(applied)==r['applied'] and (n<h or r['selected']==r['applied']),'command changed')
        if n and writer=='skill':
            grants.append(dict(start=cursor,limit=cursor+n,end=cursor+n,reason='completed',returned=True,
                               remaining=N-cursor-n,physical_can_act=cursor+n<N))
        for j in range(n):
            owners.append(writer)
            commands.append(applied[28*j:28*(j+1)])
            grip = commands[-1][-4:]
            ages.append(writes[cursor]-r['observation_ns'])
            cursor += 1
    need(cursor==N and canonical(grants)==canonical(trace['grants']) and sha(b''.join(commands))==trace['commands']
         and (samples is None or samples==commands),'sink or return drift')
    cam = trace['camera']
    need(cam['samples']==2*len(rows) and 0<cam['service_ns']<trace['loop_ns'] and
         cam['reused_packet_images']==2*delegations,'sensor accounting')
    after = [owners[g['end']] if g['end']<N else 'terminal' for g in grants]
    peak = max(t-i*STEP for i,t in enumerate(writes,1))
    return dict(ticks=N,holds=owners.count('hold'),while_pending=concurrent,direct=owners.count('direct'),
                skill=owners.count('skill'),returns=len(grants),next_tick={w:after.count(w) for w in
                ('skill','direct','hold','terminal')},queries=len(rows),truncated=clipped,no_write=late,
                max_lag_ns=peak,max_action_age_ns=max(ages,default=None),sim_ns=SPAN,loop_ns=trace['loop_ns'],
                drain_ns=trace['drained_ns']-trace['loop_ns'],camera=cam)


def run(upper,skill,h,demo):
    need(type(h) is int and 1<=h<=20 and N%h==0 and VIEWS==('agentview','robot0_eye_in_hand'),'bad chunk or view')
    paths = {'upper':upper}
    if skill:
        paths['skill'] = skill
    need(all(k.is_file() and k.suffix=='.py' for k in paths.values()),'trusted .py adapters only')
    pins = {k:source(f) for k,f in paths.items()}
    start = clock()
    with ExitStack() as stack:
        workers = {k:stack.enter_context(fixture.runtime.peer(f,pins[k],h)) for k,f in paths.items()}
        startup = clock()-start
        trace,samples = live(h,workers['upper'],workers.get('skill'))
    need(not {'robosuite','libero','mujoco'} & set(sys.modules) and pins=={k:source(f) for k,f in paths.items()},
         'simulator import or changed adapter')
    summary = audit(trace,h,skill is not None,demo=demo,samples=samples)
    return dict(schema=VERSION,synthetic=True,physical_trials=0,pace_score=None,certified=False,demo=demo,
                sources=pins,chunk=h,startup_ns=startup,summary=summary,trace=trace)


def demo_check(card,pin):
    need(digest(card)==pin and card['schema']==VERSION and card['demo'] is True and card['chunk']==20 and
         card['synthetic'] is True and card['pace_score'] is None and card['physical_trials']==0 and
         card['certified'] is False and card['sources']=={k:source(DEMO/(k+'.py')) for k in ('upper','skill')},
         'not the pinned synthetic fixture')
    a = audit(card['trace'],20,True,demo=True)
    need(canonical(a)==canonical(card['summary']),'changed summary')
    return a


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    kind = cli.add_mutually_exclusive_group(required=True)
    kind.add_argument('--demo',action='store_true')
    kind.add_argument('--upper',type=Path,help='executes trusted TEST code only')
    kind.add_argument('--verify-demo',nargs=2,metavar=('RECEIPT','PIN'))
    cli.add_argument('--skill',type=Path)
    cli.add_argument('--chunk',type=int,default=20)
    cli.add_argument('--out',type=Path)
    a = cli.parse_args()
    try:
        if not a.upper and (a.skill or a.chunk!=20):
            cli.error('the demo has fixed adapters and chunk length')
        if a.verify_demo:
            if a.out:
                cli.error('verification is read-only')
            path,pin = a.verify_demo
            result = read(Path(path))
            demo_check(result,pin)
        else:
            if a.out:
                need(not a.out.exists() and a.out.parent.is_dir(),'output must be new')
            if a.demo:
                a.upper,a.skill = DEMO/'upper.py',DEMO/'skill.py'
            result = run(a.upper,a.skill,a.chunk,a.demo)
            if a.out:
                save(a.out,result)
        print('Synthetic sink only. No physics, task or Pace score.')
        print(canonical(result['summary']))
        print('Receipt SHA-256:',digest(result))
    except (OSError,ValueError,TypeError,KeyError,IndexError,RuntimeError) as e:
        raise SystemExit(f'Clock preflight invalid; no score: {e}')
