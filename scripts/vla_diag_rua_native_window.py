"""Check trusted RUA workers with unequal native horizons and a hard 280-tick budget.

Only artificial observations and a byte sink. Adapter code runs as the current
user; this is not a sandbox or a benchmark score. No simulator is started.
"""
import argparse
from contextlib import ExitStack
from pathlib import Path
import struct
import sys
from time import perf_counter_ns as now

import numpy as np

SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS))
import vla_diag_rua_preflight as fixture
from vla_diag_rua_preflight import N, LIMIT, TEST, runtime, need, sha, canonical, save, source
from vla_diag_rua_deadline import CommandWindow
from vla_diag_rua_hybrid import Frames, INPUTS, MAX_BLOCK
from vla_diag_rua_open_control import observe

VERSION = 'rua-mixed-native-window-check-v1'
EXAMPLES = SCRIPTS.parent/'experiments/shared/codex-447-rua-unequal-horizons'
VIEWS = ('agentview', 'robot0_eye_in_hand')


def horizons(direct, skill):
    sizes = {'direct':direct}
    if skill is not None:
        sizes['skill'] = skill
    need(all(type(h) is int and 1 <= h <= MAX_BLOCK for h in sizes.values()), 'expected native widths in 1..20')
    return sizes


def validate(block, width):
    # Check the whole native response, including actions beyond the remaining budget.
    need(type(block) is np.ndarray and block.dtype == np.float32 and block.shape == (width,7)
         and np.isfinite(block).all() and np.abs(block).max() <= 1, 'invalid full native response')
    return block.astype('<f4',copy=False).tobytes()


def exercise(sink, sizes, upper, skill=None):
    frames = Frames(sink.capture,lambda t,c,p,rgb:rgb,version=VERSION,permissions={'rgb':VIEWS})
    raw = sink.state()

    def advance(u):
        nonlocal raw
        raw = sink.write(u)
        return raw

    def packet(t):
        obs = {k:raw[k] for k in INPUTS[2:]}
        for field, name in zip(INPUTS[:2],VIEWS,strict=True):
            obs[field] = host.read(name,frame=t,profile='rgb')
        return runtime.wire(observe(TEST,obs))

    blocks = []
    start = now()
    end = start+LIMIT
    host = CommandWindow(TEST,raw,advance,budget=N,wall_ns=LIMIT,frames=frames,clock=now)
    while host.tick < N:
        t = host.tick
        original = packet(t)
        block, upper_ns = upper(original,end)
        writer, skill_ns, second = 'direct', 0, None
        if block is None:
            need(skill is not None and 'skill' in sizes, 'delegation without a declared skill')
            writer = 'skill'
            second = packet(t)
            need(original == second, 'different skill observation')
            block, skill_ns = skill(second,end)
        width = sizes[writer]
        proposal = validate(block,width)
        used = min(width,N-t)
        need(now() < end, 'late proposal')
        ticket = host.issue(writer,used,frame=t)
        result = host.submit(ticket,block[:used].tolist())
        need(result == host.status(ticket) and result['status']=='completed' and not result['wall_reached'] and
             result['executed']==result['acknowledged']==used and host.tick==t+used, 'unacknowledged writes')
        blocks.append(dict(t=t,writer=writer,packet=sha(original),skill_packet=sha(second) if second else None,
                           proposal=proposal,used=used,upper_ns=upper_ns,skill_ns=skill_ns))
    wall = now()-start
    camera = dict(requests=frames.requests,hits=frames.hits,captures=frames.captures,ns=frames.wait_ns)
    return dict(blocks=blocks,wall=wall,grants=host.grants,camera=camera)


def audit(sink, sizes, result):
    """Rebuild writer, time, observation, action and ownership ledgers without issuing a command."""
    need(sizes == horizons(sizes['direct'],sizes.get('skill')) and
         set(result) == {'blocks','wall','grants','camera'}, 'bad profile')
    wall, camera, blocks = result['wall'], result['camera'], result['blocks']
    need(type(wall) is int and 0 < wall < LIMIT and len(sink.samples)==N and
         all(type(row) is bytes and len(row)==28 for row in sink.samples), 'incomplete delivery or deadline')
    counts = {w:dict(blocks=0,proposed=0,delivered=0,discarded=0) for w in ('direct','skill')}
    handbacks, captures, proposals = [], [], []
    t = upper = lower = 0
    for b in blocks:
        writer = b['writer']
        need(set(b)=={'t','writer','packet','skill_packet','proposal','used','upper_ns','skill_ns'} and
             writer in sizes and type(b['t']) is int and b['t']==t<N and b['packet']==fixture.expected_packet(t),
             'wrong observation, writer or position')
        width = sizes[writer]
        n = min(N-t,width)
        need(type(b['used']) is int and b['used']==n and type(b['proposal']) is bytes and
             len(b['proposal'])==width*28, 'native width, padding or truncation error')
        proposals.append(b['proposal'])
        x = np.frombuffer(b['proposal'],'<f4')
        need(np.isfinite(x).all() and max(abs(x)) <= 1 and
             b['proposal'][:n*28]==b''.join(sink.samples[t:t+n]), 'unsafe or changed proposal')
        delegate = writer=='skill'
        need(type(b['upper_ns']) is int and b['upper_ns']>0 and type(b['skill_ns']) is int and
             b['skill_ns']>=0 and (b['skill_ns']>0)==delegate and
             b['skill_packet']==(b['packet'] if delegate else None),'mismatched cached input or wait')
        upper += b['upper_ns']
        lower += b['skill_ns']
        for field,value in zip(('blocks','proposed','delivered','discarded'),(1,width,n,width-n),strict=True):
            counts[writer][field] += value
        captures.extend((t,name) for name in VIEWS)
        if delegate:
            handbacks.append(dict(start=t,limit=t+n,end=t+n,reason='completed',returned=True,
                                  remaining=N-t-n,physical_can_act=t+n<N))
        t += n
    need(t==N and canonical(result['grants'])==canonical(handbacks), 'incomplete or false hand-back')
    n, g = len(blocks), len(handbacks)
    need(sink.captured==captures and all(type(x) is int for x in camera.values()) and camera['ns']>0 and
         camera==dict(requests=2*(n+g),captures=2*n,hits=2*g,ns=camera['ns']), 'RGB accounting')
    other = wall-upper-lower-camera['ns']
    need(other>0, 'overlapping waits')
    takeovers = sum(l['writer']=='skill' and r['writer']=='direct' for l,r in zip(blocks,blocks[1:]))
    terminal = int(blocks[-1]['writer']=='skill')
    tape = b''.join(sink.samples)
    return dict(protocol=VERSION,synthetic=True,physical_trials=0,certified=False,widths=sizes,counts=counts,
                ticks=N,decisions=n,returns=g,terminal_returns=terminal,can_act_after_return=g-terminal,
                next_direct=takeovers,delegated_again=g-terminal-takeovers,
                last=dict(writer=blocks[-1]['writer'],used=blocks[-1]['used']),
                camera={k:camera[k] for k in ('requests','captures','hits')},
                applied=sha(tape),proposed=sha(b''.join(proposals)),
                continuous_grip_ticks=sum(v[6] not in (-1,0,1) for v in struct.iter_unpack('<7f',tape)),
                ns=dict(loop=wall,upper=upper,skill=lower,camera=camera['ns'],other=other))


def run(upper, direct_width, skill=None, skill_width=None, *, require_hybrid=False):
    need((skill is None)==(skill_width is None), 'specify both skill and its width')
    sizes = horizons(direct_width,skill_width)
    paths = dict(direct=upper)
    if skill is not None:
        paths['skill'] = skill
    need(not require_hybrid or skill is not None, 'a skill is required for hybrid mode')
    need(all(p.is_file() and p.suffix=='.py' for p in paths.values()), 'expected trusted Python adapters')
    pins = {k:source(p) for k,p in paths.items()}
    sink = fixture.Sink()
    start = now()
    with ExitStack() as stack:
        peers = {k:stack.enter_context(runtime.peer(p,pins[k],sizes[k])) for k,p in paths.items()}
        startup = now()-start
        trace = exercise(sink,sizes,peers['direct'],peers.get('skill'))
    need(pins == {k:source(p) for k,p in paths.items()} and not {'mujoco','robosuite','libero'} & set(sys.modules),
         'changed code or simulator import')
    report = audit(sink,sizes,trace)
    need(not require_hybrid or report['next_direct']>0,'no skill followed by direct control')
    return dict(report,sources=pins,startup_ns=startup)


def demo():
    # Independently reconstruct the 280 rows, not just agreement between two adapters.
    expected = sha(b''.join(struct.pack('<7f',*((((t*7+i)%251)-125)/128 for i in range(7))) for t in range(N)))
    reports = {}
    for mode in ('direct','delegate','direct_first','skill_first'):
        args = () if mode=='direct' else (EXAMPLES/'motor.py',12)
        r = run(EXAMPLES/(mode+'.py'),10,*args,require_hybrid=mode.endswith('_first'))
        need(r['applied']==expected, 'unexpected demo tape')
        reports[mode] = r
    return reports


def text(reports):
    lines = ['Synthetic wire check only. No physics, success or deployment timing score.',
             'path | ticks: direct + skill | last writer: used/native | returns -> direct / skill / end | RGB captures + hits']
    for name, r in reports.items():
        counts = r['counts']
        writer = r['last']['writer']
        lines.append(f"{name} | {counts['direct']['delivered']} + {counts['skill']['delivered']} | "
                     f"{writer}: {r['last']['used']}/{r['widths'][writer]} | {r['returns']} -> "
                     f"{r['next_direct']} / {r['delegated_again']} / {r['terminal_returns']} | "
                     f"{r['camera']['captures']} + {r['camera']['hits']}")
    return '\n'.join(lines)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    how = cli.add_mutually_exclusive_group(required=True)
    how.add_argument('--demo',action='store_true')
    how.add_argument('--upper',type=Path)
    cli.add_argument('--direct-width',type=int)
    cli.add_argument('--skill',type=Path)
    cli.add_argument('--skill-width',type=int)
    cli.add_argument('--require-hybrid',action='store_true')
    cli.add_argument('--out',type=Path)
    cli.add_argument('--text',action='store_true')
    args = cli.parse_args()
    if args.out and (args.out.exists() or not args.out.parent.is_dir()):
        cli.error('output must be new')
    try:
        if args.demo:
            if args.require_hybrid or any(v is not None for v in (args.direct_width,args.skill,args.skill_width)):
                cli.error('demo has a fixed four-path schedule')
            result = demo()
        else:
            result = run(args.upper,args.direct_width,args.skill,args.skill_width,require_hybrid=args.require_hybrid)
        if args.out:
            save(args.out,result)
        print(text(result if args.demo else {'adapter':result}) if args.text else canonical(result))
    except (ValueError,TimeoutError,OSError,RuntimeError) as exc:
        cli.error(f'preflight failed: {exc}. No benchmark score.')


if __name__ == '__main__': main()
