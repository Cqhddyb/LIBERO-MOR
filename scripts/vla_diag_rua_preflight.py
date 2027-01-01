"""Run a trusted continuous RUA adapter in the real worker with synthetic inputs, before registration.

No simulator or task is opened. Adapter code actually executes: this is not a sandbox.
"""
import argparse
from contextlib import ExitStack
from pathlib import Path
import struct
import sys
from time import perf_counter_ns
import numpy as np

SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0,str(SCRIPTS))
import vla_diag_pair_runtime as runtime
from vla_diag_pair_host import canonical,need,save,sha,source
from vla_diag_rua_hybrid import INPUTS

EXAMPLE = SCRIPTS.parent/'experiments/shared/codex-423-rua-adapter-preflight'
TEST = 'Adapter check only: inspect the two synthetic images and return a control block.'
N = 280
LIMIT = 120_000_000_000


class Sink:
    """A byte sink, never a robot. Vary every frame independently of any action."""
    def __init__(self):
        self.samples = []
        self.captured = []
        self.screen = {'synthetic':True}

    def state(self):
        t = len(self.samples)
        return {INPUTS[2]:np.array([t/1000.,0.,1.10],np.float32),
                INPUTS[3]:np.array([0.,0.,0.,1.],np.float32),
                INPUTS[4]:np.array([.02,-.02],np.float32)}

    def write(self,u):
        need(len(self.samples)<N and u.shape==(7,) and u.dtype==np.float32 and
             np.isfinite(u).all() and np.max(np.abs(u))<=1,'bad sink action')
        self.samples.append(u.astype('<f4',copy=False).tobytes())
        return self.state()

    def capture(self,name):
        t = len(self.samples)
        self.captured.append((t,name))
        rgb = np.empty((256,256,3),np.uint8)
        rgb[:,:,0] = np.arange(256,dtype=np.uint8)
        rgb[:,:,1] = np.arange(256,dtype=np.uint8)[:,None]
        rgb[:,:,2] = (t+runtime.sim.VIEWS.index(name)*101)%256
        return rgb


def expected_packet(t):
    """Reconstruct the synthetic wire independently, outside the measured loop."""
    text = TEST.encode('utf8')
    y,x = np.indices((256,256),dtype=np.uint8)
    images = [np.stack((x,y,np.full_like(x,(t+offset)%256)),axis=-1).tobytes() for offset in (0,101)]
    state = struct.pack('<9f',t/1000,0,1.1,0,0,0,1,.02,-.02)
    return sha(struct.pack('<I',len(text))+text+b''.join(images)+state)


def audit(h,sink,tape,wall,trace,skill_present):
    need(type(h) is int and 1<=h<=20 and N%h==0 and type(wall) is int and 0<wall<LIMIT,
         'bad control interval or clock')
    need(set(trace)=={'blocks','grants','camera'},'incomplete preflight trace')
    blocks = trace['blocks']
    n = N//h
    need(len(blocks)==n and len(sink.samples)==N and len(tape)==N*28 and tape==b''.join(sink.samples),
         'incomplete or mismatched synthetic delivery')
    need(sink.captured==[(t,k) for t in range(0,N,h) for k in runtime.sim.VIEWS], 'missing or redundant sample')
    need(all(len(row)==28 for row in sink.samples),'short synthetic write')
    grants = []
    for j,b in enumerate(blocks):
        t = j*h
        need(set(b)=={'at','selected','applied','writer','packet','upper_ns','skill_ns'} and
             all(type(b[k]) is int for k in ('at','upper_ns','skill_ns')) and b['packet']==expected_packet(t),
             'incorrect synthetic input or dispatch fields')
        need(b['at']==t and b['selected']==b['applied']==sha(tape[t*28:(t+h)*28]),'proposal changed in transport')
        need(b['writer'] in ('direct','skill') and b['upper_ns']>0 and b['skill_ns']>=0 and
             (b['writer']=='skill')==(b['skill_ns']>0),'writer or waiting time mismatch')
        if b['writer']=='skill':
            need(skill_present,'unexpected skill command')
            grants.append(dict(start=t,limit=t+h,end=t+h,reason='completed',returned=True,
                               remaining=N-t-h,physical_can_act=t+h<N))
    need(canonical(trace['grants'])==canonical(grants),'missing return or incorrect remaining budget')
    g = len(grants)
    cam = trace['camera']
    need(all(type(v) is int for v in cam.values()) and cam==dict(requests=2*(n+g),captures=2*n,hits=2*g,ns=cam['ns']) and cam['ns']>0,'bad frame accounting')
    upper = sum(b['upper_ns'] for b in blocks)
    skill = sum(b['skill_ns'] for b in blocks)
    need(upper+skill+cam['ns']<wall<LIMIT,'overlapping or late clocks')
    switches = sum(a['writer']=='skill' and b['writer']=='direct' for a,b in zip(blocks,blocks[1:]))
    remaining = sum(g['physical_can_act'] for g in grants)
    actions = np.frombuffer(tape,'<f4').reshape(N,7)
    need(np.isfinite(actions).all() and np.abs(actions).max()<=1,'invalid delivered commands')
    grip = actions[:,6]
    return dict(schema='rua-adapter-preflight-v1',synthetic=True,physical_trials=0,certified=False,
                chunk=h,blocks=n,commands=N,upper_writes=n-g,skill_writes=g,returns=g,
                remaining_after_return=remaining,terminal_returns=g-remaining,next_direct=switches,
                delegated_again=remaining-switches,hybrid_transition_observed=switches>0,
                skill_path='observed' if g else 'untested' if skill_present else 'absent',
                gripper_outside_minus_one_zero_one=int(np.count_nonzero(~np.isin(grip,(-1,0,1)))),
                distinct_gripper_values=len(np.unique(grip)),applied_sha256=sha(tape),
                camera={k:cam[k] for k in ('requests','captures','hits')},
                time_ns=dict(loop=wall,upper_wait=upper,skill_wait=skill,camera=cam['ns'],
                             other=wall-upper-skill-cam['ns']))


def run(upper,skill,h,require_hybrid=False):
    need(type(h) is int and 1<=h<=20 and N%h==0,'chunk must divide 280 and be 1..20')
    need(not require_hybrid or skill is not None,'--require-hybrid needs --skill')
    paths = {'upper':upper}
    if skill is not None:
        paths['skill'] = skill
    need(all(path.is_file() and path.suffix=='.py' for path in paths.values()), 'expected local .py files')
    pins = {k:source(path) for k,path in paths.items()}
    need(runtime.sim.VIEWS==('agentview','robot0_eye_in_hand'),'unexpected camera order')
    start = perf_counter_ns()
    with ExitStack() as stack:
        peers = {k:stack.enter_context(runtime.peer(path,pins[k],h)) for k,path in paths.items()}
        startup = perf_counter_ns()-start
        sink = Sink()
        fixture = dict(ticks=N,wall_limit_ns=LIMIT,screen={'synthetic':True})
        delivered = runtime.control(fixture,sink.state(),sink.write,sink,TEST,{'chunk':h},
                                    peers['upper'],peers.get('skill'))
    need(not {'robosuite','libero','mujoco'} & set(sys.modules),'unexpected simulator import')
    need(pins=={k:source(path) for k,path in paths.items()}, 'adapter changed during preflight')
    report = audit(h,sink,*delivered,skill is not None)
    need(not require_hybrid or report['hybrid_transition_observed'],
         'did not observe a skill block followed by an upper write; terminal return is not a takeover')
    return dict(report,sources=pins,startup_ns=startup)


def text(r):
    t,c = r['time_ns'],r['camera']
    return '\n'.join([
        'Synthetic adapter check only. No task, physical action, replay, or Pace score.',
        f"Delivered {r['commands']} float32 x 7 commands in {r['blocks']} blocks; skill path: {r['skill_path']}.",
        f"Upper writes {r['upper_writes']}; delegated {r['skill_writes']}; returned {r['returns']}; "
        f"next direct {r['next_direct']}; delegated again {r['delegated_again']}; terminal {r['terminal_returns']}.",
        f"Gripper writes outside {{-1,0,1}}: {r['gripper_outside_minus_one_zero_one']}; "
        f"distinct values: {r['distinct_gripper_values']}.",
        f"RGB reads {c['requests']}; actual samples {c['captures']}; cache hits {c['hits']}.",
        f"Startup {r['startup_ns']/1e9:.3f}s (outside loop). Loop {t['loop']/1e9:.3f}s includes "
        f"upper {t['upper_wait']/1e9:.3f}s, skill {t['skill_wait']/1e9:.3f}s, synthetic camera {t['camera']/1e9:.3f}s."])


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    kind = cli.add_mutually_exclusive_group(required=True)
    kind.add_argument('--demo',action='store_true',help='use two synthetic diagnostic fixtures')
    kind.add_argument('--upper',type=Path,help='execute trusted adapter in a fresh CPU worker')
    cli.add_argument('--skill',type=Path)
    cli.add_argument('--chunk',type=int,default=20)
    cli.add_argument('--require-hybrid',action='store_true',help='require at least one skill-to-direct transition')
    cli.add_argument('--text',action='store_true')
    cli.add_argument('--out',type=Path)
    args = cli.parse_args()
    if args.demo:
        if args.skill or args.chunk!=20:
            cli.error('demo has its own skill and uses chunk 20')
        args.upper,args.skill = EXAMPLE/'example_upper.py',EXAMPLE/'example_skill.py'
    if args.out and (args.out.exists() or not args.out.parent.is_dir()):
        cli.error('output must be a new file in an existing directory')
    try:
        result = run(args.upper,args.skill,args.chunk,args.require_hybrid)
        if args.out:
            save(args.out,result)
        print(text(result) if args.text else canonical(result))
    except (ValueError,TimeoutError,OSError,RuntimeError) as exc:
        cli.error(f'preflight failed ({type(exc).__name__}): {exc}. Check worker stderr, reset(), predict(), '
                  'float32[chunk,7] within [-1,1], and the delegation path. No benchmark score.')


if __name__=='__main__':
    main()
