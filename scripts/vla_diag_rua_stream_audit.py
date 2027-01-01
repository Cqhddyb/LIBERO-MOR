"""Audit a recorded 560-tick stream through RUA processes, never a live actor or robot.

The organizer must first authenticate the original episode and reserve the audit.
The public reader needs neither raw input frames nor the archived action stream.
"""
import argparse
from contextlib import ExitStack
from dataclasses import dataclass
import json
from pathlib import Path
import struct
import sys
from tempfile import TemporaryDirectory

SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0,str(SCRIPTS))
import vla_diag_rua_recorded_motor as recorded
from vla_diag_rua_fixture import FixtureCommandWindow, HORIZON, PROFILE
from vla_diag_rua_recorded_motor import codec, fixed, w, need, digest, canonical, sha, save, source
from vla_diag_pair_host import valid

VERSION = 'rua-native-560-stream-v1'
ROUTES = fixed.ROUTES
STUDY = SCRIPTS.parent/'experiments/shared/codex-462-rua-native-pair-fidelity'


@dataclass(frozen=True)
class Stream:
    width: int
    observations: list
    lookup: dict
    commands: bytes
    binding: dict


def prepare(manifest, text, exchanges):
    """Read only the native predict pairs, not resets or control messages.

    manifest is supplied independently by the organizer, never by the lookup worker.
    Raw images here are bottom row first (unlike some other RUA panels).
    """
    fields = {'episode','width','ticks','instruction','first_rgb','packets','commands'}
    need(type(manifest) is dict and set(manifest)==fields and valid(manifest['episode']) and
         type(text) is str and sha(text.encode('utf8'))==manifest['instruction'], 'wrong source or instruction')
    h = manifest['width']
    w.horizons(h,h)
    need(type(manifest['ticks']) is int and manifest['ticks']==HORIZON and HORIZON%h==0 and
         type(manifest['packets']) is list and len(manifest['packets'])==HORIZON//h,
         'require exactly 560 ticks and complete blocks')
    observations,lookup,blocks = [],{},[]
    size = 256*256*3
    for i,((raw,reply),expected) in enumerate(zip(exchanges,manifest['packets'],strict=True)):
        need(type(raw) is bytes and sha(raw)==expected and type(reply) is bytes and len(reply)<=65536,
             'changed observation, order or answer framing')
        key,obs = recorded.unpack(raw,text)
        if not i:
            pixels = raw.split(b'\n',1)[1]
            need(manifest['first_rgb']=={v:sha(pixels[j*size:(j+1)*size]) for j,v in enumerate(w.VIEWS)},
                 'wrong initial pixel bytes')
        block,_ = recorded.native.decode(reply,h)
        values = json.loads(reply)['chunk']
        need(block.tolist()==values and all(type(x) in (int,float) for row in values for x in row),
             'lossy or untyped response')
        need(key not in lookup,'ambiguous typed observation')
        lookup[key] = [i,block.tolist()]
        observations.append(obs)
        blocks.append(w.validate(block,h))
    commands = b''.join(blocks)
    need(len(commands)==28*HORIZON and sha(commands)==manifest['commands'],'not the actual episode tape')
    binding = dict(manifest=digest(manifest),typed_sequence=digest(list(lookup)),commands=sha(commands),
                   nonternary_grip_ticks=sum(u[-1] not in (-1.,0.,1.) for u in struct.iter_unpack('<7f',commands)))
    return Stream(h,observations,lookup,commands,binding)


def audit(route,h,commands,writes,grants,camera):
    """Check an observed receipt against the complete schedule, including the last return."""
    w.horizons(h,h)
    need(route in ROUTES and HORIZON%h==0 and valid(commands),'invalid schedule or action commitment')
    n = HORIZON//h
    delegated = set(range(n)) if route=='delegate' else set(range(0,n,2)) if route=='alternate' else set()
    expected = [dict(writer='skill' if i in delegated else 'direct',start=i*h,requested=h,
                     status='completed',acknowledged=h,executed=h,wall_reached=False) for i in range(n)]
    returns = [dict(start=i*h,end=(i+1)*h,limit=(i+1)*h,remaining=HORIZON-(i+1)*h,reason='completed',
                    returned=True,physical_can_act=i+1<n) for i in sorted(delegated)]
    need(canonical(writes)==canonical(expected) and canonical(grants)==canonical(returns),
         'wrong writer, partial delivery or lost/extra handback')
    need(canonical(camera)==canonical(dict(requests=2*(n+len(returns)),captures=2*n,hits=2*len(returns))),
         'unexpected image cost or reuse')
    next_writers = [writes[x['end']//h]['writer'] if x['physical_can_act'] else 'end' for x in grants]
    ticks = sum(x['executed'] for x in writes if x['writer']=='skill')
    return dict(commands=commands,camera=camera,blocks=len(writes),direct_ticks=HORIZON-ticks,skill_ticks=ticks,
                returns=len(grants),terminal=next_writers.count('end'),redelegated=next_writers.count('skill'),
                next_direct=next_writers.count('direct'),usable_returns=sum(x['physical_can_act'] for x in grants),
                trace=digest([writes,grants]))


def route_check(stream,route,upper,skill,deadline):
    """Use only a byte sink. Intermediate ticks have no sensor readout or physics."""
    h = stream.width
    need(route in ROUTES and (route=='direct')==(skill is None),'wrong participant roles')
    text = stream.observations[0]['instruction']
    actions,reads,writes = [],[],[]
    def capture(name):
        reads.append((len(actions),name))
        return current[name+'_image']
    def acknowledge(row):
        tick = len(actions)
        raw = row.astype('<f4',copy=False).tobytes()
        need(raw==stream.commands[28*tick:28*(tick+1)],'changed delivered command')
        actions.append(raw)
        # Only the registered decision boundaries expose an observation to a worker.
        return stream.observations[min(len(actions)//h,len(stream.observations)-1)]
    def packet(tick):
        obs = {k:current[k] for k in codec.STATE}
        for camera in w.VIEWS:
            obs[camera+'_image'] = host.read(camera,frame=tick,profile='rgb')
        return w.runtime.wire(w.observe(text,obs))
    frames = w.Frames(capture,lambda t,c,p,x:x,version=VERSION,permissions={'rgb':w.VIEWS})
    host = FixtureCommandWindow(text,stream.observations[0],acknowledge,budget=HORIZON,
                                wall_ns=deadline-w.now(),frames=frames,clock=w.now)
    for i,current in enumerate(stream.observations):
        at = i*h
        state = host.availability()
        need(current['instruction']==text and host.tick==len(actions)==at and state['can_issue'] and
             state['physical_ticks_left']==HORIZON-at,'instruction or time changed')
        blob = packet(at)
        block,_ = upper(blob,deadline)
        writer = 'direct'
        if block is None:
            need(skill is not None,'unexpected delegation')
            request = packet(at)
            need(request==blob,'delegation changed the sensor input')
            block,_ = skill(request,deadline)
            writer = 'skill'
        need(w.validate(block,h)==stream.commands[at*28:(at+h)*28],'proposal differs from native')
        token = host.issue(writer,h,frame=at)
        reply = host.submit(token,block.tolist())
        need(reply==host.status(token) and reply['status']=='completed' and reply['wall_reached'] is False,
             'incomplete command')
        writes.append(reply)
        if i==0:
            first = token
    end = host.availability()
    need(host.status(first)==writes[0] and host.tick==HORIZON and not end['can_issue'] and
         end['physical_ticks_left']==0 and b''.join(actions)==stream.commands,'lost history or changed bytes')
    need(reads==[(t,k) for t in range(0,HORIZON,h) for k in w.VIEWS],'missing, stale or extra capture')
    camera = dict(requests=frames.requests,captures=frames.captures,hits=frames.hits)
    summary = audit(route,h,sha(b''.join(actions)),writes,host.grants,camera)
    return dict(writes=writes,grants=host.grants,summary=summary)


def collect(stream,reserve):
    """The caller must durably reserve each route before any corresponding IPC."""
    results = {}
    with TemporaryDirectory() as folder:
        base = Path(folder)
        save(base/'motor.json',stream.lookup)
        for src,names in ((fixed.HELPER,[r+'.py' for r in (*ROUTES,'skill')]),(fixed.CODEC,[fixed.CODEC.name])):
            raw = src.read_bytes().replace(b'\r\n',b'\n')
            need(sha(raw)==source(src),'changed lookup')
            for name in names:
                with (base/name).open('xb') as f:
                    f.write(raw)
        def worker(writer):
            return w.runtime.peer(base/(writer+'.py'),source(fixed.HELPER),stream.width)
        for route in ROUTES:
            complete = reserve(route,stream.binding)
            need(callable(complete),'route must be reserved')
            deadline = w.now()+w.LIMIT
            with ExitStack() as stack:
                upper = stack.enter_context(worker(route))
                skill = None if route=='direct' else stack.enter_context(worker('skill'))
                row = route_check(stream,route,upper,skill,deadline)
            need(w.now()<deadline,'late route close')
            complete(row)
            results[route] = row
    return dict(protocol=VERSION,profile=PROFILE,width=stream.width,binding=stream.binding,routes=results,
                autonomous=False,new_model_calls=0,new_physics=0,success=None,pace=None)


def verify(row,expected):
    """Recompute the schedule and accounting. expected is the independently frozen binding."""
    need(type(expected) is dict and set(expected)=={'manifest','typed_sequence','commands','nonternary_grip_ticks'} and
         all(valid(expected[k]) for k in ('manifest','typed_sequence','commands')) and
         type(expected['nonternary_grip_ticks']) is int and 0<=expected['nonternary_grip_ticks']<=HORIZON and
         canonical(expected)==canonical(row['binding']),'unregistered stream')
    need(row['protocol']==VERSION and row['profile']==PROFILE and set(row['routes'])==set(ROUTES) and
         row['autonomous'] is False and row['success'] is row['pace'] is None and
         canonical([row['new_model_calls'],row['new_physics']])=='[0,0]', 'wrong evidence scope')
    summaries = {}
    for route in ROUTES:
        path = row['routes'][route]
        checked = audit(route,row['width'],expected['commands'],path['writes'],path['grants'],path['summary']['camera'])
        need(canonical(checked)==canonical(path['summary']),'route summary mismatch')
        summaries[route] = checked
    return summaries


def text_card(summaries):
    lines = ['560-tick RUA transport only. No new policy, physics, success or Pace.',
             'Route | Direct + skill ticks | Returned (direct / redelegate / end) | RGB reads (source + reuse)']
    for name in ROUTES:
        rows = [s[name] for s in summaries]
        def total(k):
            return sum(r[k] for r in rows)
        def images(k):
            return sum(r['camera'][k] for r in rows)
        lines.append(f"{name} | {total('direct_ticks')} + {total('skill_ticks')} | {total('returns')} "
                     f"({total('next_direct')} / {total('redelegated')} / {total('terminal')}) | "
                     f"{images('requests')} ({images('captures')} + {images('hits')})")
    return '\n'.join(lines)


def demo():
    """Artificial full-length input; the helper sees observations, not the schedule index."""
    import numpy as np
    h = 8
    text = 'Check continuous delivery without task labels.'
    blobs = []
    rows = np.linspace(-.99,.99,HORIZON*7,dtype=np.float32).reshape(HORIZON,7)
    rows[279:281,6] = [-0.,0.]
    def encode(doc):
        return json.dumps(doc,allow_nan=False).encode('ascii')+b'\n'
    for t in range(0,HORIZON,h):
        state = dict(instruction=text,robot0_eef_pos=[t/1024.,0.,.1],robot0_eef_quat=[0.,0.,0.,1.],
                     robot0_gripper_qpos=[.01,-.01])
        header = encode(dict(op='predict',state=state,views=list(codec.VIEWS)))
        frame = np.repeat((np.arange(256,dtype=np.uint8)+t%256)[:,None],768,axis=1)
        raw = header+frame.tobytes()+(frame^31).tobytes()
        blobs.append((raw,encode(dict(chunk=rows[t:t+h].tolist(),ms=1.0))))
    first = blobs[0][0].split(b'\n',1)[1]
    return dict(episode=digest(['synthetic',VERSION]),width=h,ticks=HORIZON,instruction=sha(text.encode()),
                first_rgb={k:sha(first[i*196608:(i+1)*196608]) for i,k in enumerate(w.VIEWS)},
                packets=[sha(x) for x,_ in blobs],commands=sha(rows.astype('<f4').tobytes())),text,blobs


def synthetic():
    stream = prepare(*demo())
    pending = set()
    def fixture_only(route,binding):
        need(route not in pending and binding==stream.binding,'reused fixture route')
        pending.add(route)
        return lambda _:None
    return [verify(collect(stream,fixture_only),stream.binding)]


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument('--demo',action='store_true',help='local CPU workers, artificial input')
    mode.add_argument('--example',action='store_true',help='recount two archived streams without executing a worker')
    cli.add_argument('--kit',type=Path,help='optional verified 236 full kit for the example')
    cli.add_argument('--text',action='store_true')
    args = cli.parse_args()
    if args.demo:
        need(args.kit is None,'demo has no kit')
        rows = synthetic()
        label = 'Synthetic input with independent continuous gripper values'
    else:
        sys.path.insert(0,str(STUDY))
        import source462
        with TemporaryDirectory() as folder:
            if args.kit is None:
                kit = Path(folder).resolve()/'full'
                source462.orig.panel.entry.kit.export(kit,'full')
            else:
                kit = args.kit.resolve(strict=True)
            rows = source462.example(kit)
        label = 'OpenVLA-OFT | two recorded directions, one start | scripted lookup'
    if args.text:
        print(label+'\n'+text_card(rows))
    else:
        print(canonical(dict(protocol=VERSION,source=label,rows=rows,autonomous=False,
                             new_model_calls=0,new_physics=0,success=None,pace=None)))


if __name__=='__main__':
    main()
