"""Replay a fixed native motor ledger through real RUA pipes without running its producer or physics."""
import argparse
import json
import math
from pathlib import Path
import struct
import sys
from tempfile import TemporaryDirectory

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import vla_diag_rua_native_window as window
from vla_diag_pair_host import canonical, digest, need, sha, save, source, valid

STUDY = HERE.parent/'experiments/shared/codex-455-rua-fixed-motor-parity'
HELPER = STUDY/'replay455.py'
CODEC = HERE/'vla_diag_rua_native_codec.py'
N = window.N
PROTOCOL = 'rua-fixed-native-motor-v1'
DEMO = sha(b'non-model/455/float-ramp')
ROUTES = ('direct','delegate','alternate')


def packet(t):
    """Native worker bytes plus independent expected typed input, without using the RUA encoder."""
    need(type(t) is int and 0<=t<N,'bad tick')
    text = window.TEST.encode('utf8')
    y,x = np.indices((256,256),dtype=np.uint8)
    images = b''.join(np.stack((x,y[::-1],np.full_like(x,(t+offset)%256)),axis=-1).tobytes()
                      for offset in (0,101))
    floats = struct.pack('<9f',t/1000,0,1.1,0,0,0,1,.02,-.02)
    state = struct.unpack('<9f',floats)
    header = dict(op='predict',views=['agentview_image','robot0_eye_in_hand_image'],state=dict(
        instruction=window.TEST,robot0_eef_pos=state[:3],robot0_eef_quat=state[3:7],robot0_gripper_qpos=state[7:]))
    identity = sha(struct.pack('<I',len(text))+text+images+floats)
    return (canonical(header)+'\n').encode('ascii')+images,identity


def plan(policy,width):
    need(valid(policy) and type(width) is int and 1<=width<=20,'expected 64 lowercase hex digits and width 1..20')
    blocks = []
    for t in range(0,N,width):
        data,key = packet(t)
        blocks.append(dict(t=t,packet=sha(data),typed=key))
    need(len(set(b['typed'] for b in blocks))==len(blocks),'non-unique lookup keys')
    return dict(protocol=PROTOCOL,policy=policy,width=width,ticks=N,blocks=blocks)


def demo(width):
    frozen = plan(DEMO,width)
    blocks = []
    for row in frozen['blocks']:
        start = row['t']
        chunk = [[(((t*7+i)%251)-125)/128 for i in range(7)] for t in range(start,start+width)]
        blocks.append(dict(t=start,packet=row['packet'],chunk=chunk))
    return frozen,dict(pin=digest(frozen),blocks=blocks)


def verify(frozen,answers):
    """Input is a locally reconstructed plan, never a submitted path, action program or policy."""
    width = frozen['width']
    need(type(answers) is dict and set(answers)=={'pin','blocks'} and answers['pin']==digest(frozen) and
         type(answers['blocks']) is list and len(answers['blocks'])==len(frozen['blocks']),'wrong plan or coverage')
    lookup,tape = {},bytearray()
    for i,(row,reply) in enumerate(zip(frozen['blocks'],answers['blocks'],strict=True)):
        need(type(reply) is dict and set(reply)=={'t','packet','chunk'} and type(reply['t']) is int and
             reply['t']==row['t']==i*width and reply['packet']==row['packet'],'wrong input or order')
        chunk = reply['chunk']
        need(type(chunk) is list and len(chunk)==width and all(type(r) is list and len(r)==7 and
             all(type(x) in (float,int) and -1<=x<=1 and math.isfinite(x) for x in r) for r in chunk),
             'expected complete finite normalized rows')
        raw = struct.pack('<'+'7f'*width,*(x for r in chunk for x in r))
        need(list(struct.iter_unpack('<7f',raw))==[tuple(r) for r in chunk],'not lossless float32')
        tape.extend(raw)
        lookup[row['typed']] = [i,chunk]
    need(len(lookup)==len(frozen['blocks']),'ambiguous native stream')
    return lookup,bytes(tape)


def expected(width,route,tape):
    """Rebuild schedule and budgets before checking actual host output, including unexecuted rows."""
    need(route in ROUTES,'unknown route')
    modes = ['skill' if route=='delegate' or (route=='alternate' and i%2==0) else 'direct'
             for i in range(len(range(0,N,width)))]
    n = len(modes)
    need(len(tape)==n*width*28,'incomplete native tape')
    final = N-(n-1)*width
    g = modes.count('skill')
    terminal = int(modes[-1]=='skill')
    counts = {}
    sizes = {'direct':width} if route=='direct' else {'direct':width,'skill':width}
    for role in ('direct','skill'):
        num = modes.count(role)
        discard = (width-final) if role==modes[-1] else 0
        counts[role] = dict(blocks=num,proposed=num*width,delivered=num*width-discard,discarded=discard)
    next_direct = sum(a=='skill' and b=='direct' for a,b in zip(modes,modes[1:]))
    return dict(ticks=N,widths=sizes,decisions=n,counts=counts,proposed=sha(tape),applied=sha(tape[:28*N]),
                last=dict(writer=modes[-1],used=final),camera=dict(requests=2*(n+g),captures=2*n,hits=2*g),
                returns=g,terminal_returns=terminal,can_act_after_return=g-terminal,next_direct=next_direct,
                delegated_again=g-terminal-next_direct,
                continuous_grip_ticks=sum(row[-1] not in (-1,0,1) for row in struct.iter_unpack('<7f',tape[:28*N])))


def compare(width,route,tape,observed):
    want = expected(width,route,tape)
    need(canonical({k:observed.get(k) for k in want})==canonical(want),'host differs from native stream or schedule')
    return {k:observed[k] for k in want}


def replay(frozen,answers):
    need(canonical(frozen)==canonical(plan(frozen['policy'],frozen['width'])),'input plan changed')
    lookup,tape = verify(frozen,answers)
    width = frozen['width']
    reports = {}
    files = (HELPER,CODEC,HERE/'vla_diag_pair_worker.py',HERE/'vla_diag_pair_runtime.py',
             HERE/'vla_diag_rua_preflight.py',HERE/'vla_diag_rua_native_window.py',
             HERE/'vla_diag_rua_hybrid.py',HERE/'vla_diag_rua_deadline.py',Path(__file__).resolve())
    sources = {p.name:source(p) for p in files}
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        # Only the checked-in lookup code runs. Actions never become source text.
        save(folder/'motor.json',lookup)
        for p,names in ((CODEC,[CODEC.name]),(HELPER,[v+'.py' for v in (*ROUTES,'skill')])):
            raw = p.read_bytes().replace(b'\r\n',b'\n')
            need(sha(raw)==sources[p.name],'implementation drift')
            for name in names:
                with (folder/name).open('xb') as f:
                    f.write(raw)
        for route in ROUTES:
            more = () if route=='direct' else (folder/'skill.py',width)
            out = window.run(folder/(route+'.py'),width,*more,require_hybrid=route=='alternate')
            reports[route] = compare(width,route,tape,out)
    need(not {'libero','mujoco','robosuite','torch'}.intersection(sys.modules),'model or simulator in readback')
    return dict(protocol=PROTOCOL,policy=frozen['policy'],demo=frozen['policy']==DEMO,plan=digest(frozen),
                answers=digest(answers),sources=sources,blocks=len(lookup),width=width,routes=reports,
                new_inferences=0,physical_trials=0,certified=False,success=None,pace=None)


def ledger(path,seal):
    def unique(pairs):
        obj = dict(pairs)
        need(len(obj)==len(pairs),'duplicate field')
        return obj
    need(path.is_file() and not path.is_symlink() and path.stat().st_size<=1_000_000,'bad answer file')
    raw = path.read_bytes()
    need(sha(raw)==seal,'expected exact file seal')
    return json.loads(raw,object_pairs_hook=unique)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    group = cli.add_mutually_exclusive_group(required=True)
    group.add_argument('--demo',action='store_true')
    group.add_argument('--plan',action='store_true')
    group.add_argument('--ledger',type=Path)
    cli.add_argument('--policy')
    cli.add_argument('--width',type=int,required=True)
    cli.add_argument('--pin')
    cli.add_argument('--seal')
    cli.add_argument('--out',type=Path)
    cli.add_argument('--text',action='store_true')
    args = cli.parse_args()
    try:
        if args.out:
            need(not args.out.exists() and not args.out.is_symlink() and args.out.parent.is_dir(),'new output only')
        if args.demo:
            need(all(v is None for v in (args.policy,args.pin,args.seal)),'demo identity is fixed')
            result = replay(*demo(args.width))
        else:
            need(args.policy!=DEMO,'use --demo for the reserved fixture')
            frozen = plan(args.policy,args.width)
            if args.plan:
                need(args.pin is args.seal is None,'plan accepts no seal')
                result = dict(pin=digest(frozen),plan=frozen)
            else:
                need(args.pin==digest(frozen) and valid(args.seal),'missing or incorrect plan or seal')
                result = replay(frozen,ledger(args.ledger,args.seal))
        if args.out:
            save(args.out,result)
        if not args.text:
            print(canonical(result))
        elif args.plan:
            print('Plan:',result['pin'],'| synthetic packets:',len(frozen['blocks']),'| no motor calls')
        else:
            print(window.text(result['routes']))
            print('Fixed native blocks:',result['blocks'],'| Applied SHA-256:',result['routes']['direct']['applied'])
            print('One ledger replayed three ways; no inference, physical trial or success claim.')
    except (OSError,ValueError,RuntimeError,TimeoutError) as exc:
        cli.error(str(exc))


if __name__=='__main__':
    main()
