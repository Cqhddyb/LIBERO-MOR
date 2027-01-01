"""Check a pair of fixed gripper overrides against a no-answer control, without shifting the motor clock."""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from vla_diag_rua_release_deadline import WIDTH, MODES, validate, require, sha, schedule

POLICIES = ('last', 'skill')
ARMS = ('no_reply', 'selected', 'opposite')


def prepare(selected, opposite, skill, handoff, window, policy):
    """Preserve the common six-axis schedule. Only the gripper in the indicated slot may differ."""
    for tape in (selected, opposite, skill):
        validate(tape)
    ticks = len(selected)//WIDTH
    require(len(selected)==len(opposite)==len(skill) and type(handoff) is type(window) is int and
            0<handoff<handoff+window<=ticks and policy in POLICIES, 'invalid slot or policy')
    a, b = handoff*WIDTH, (handoff+window)*WIDTH
    require(selected[:a]==opposite[:a]==skill[:a] and selected[b:]==opposite[b:]==skill[b:],
            'sources differ outside the slot')
    neutral = bytearray(selected)
    for i in range(a,b,WIDTH):
        require(selected[i:i+24]==opposite[i:i+24] and selected[i+24:i+28]!=opposite[i+24:i+28],
                'expected a pure gripper contrast on every slot tick')
        neutral[i+24:i+28] = selected[a-4:a] if policy=='last' else skill[i+24:i+28]
    return bytes(neutral)


def tapes(selected, opposite, skill, handoff, window, policy, roundtrip_ns, mode):
    base = prepare(selected,opposite,skill,handoff,window,policy)
    timing = schedule(len(base)//WIDTH,handoff,roundtrip_ns,mode)
    k = WIDTH*(handoff+min(window,timing['required']))
    return (base,base[:k]+selected[k:],base[:k]+opposite[k:])


def audit(selected, opposite, skill, handoff, window, policy, roundtrip_ns, mode, *, received=None):
    """Return byte-level receipts, never infer actual authorship from an identical command."""
    args = selected,opposite,skill,handoff,window,policy,roundtrip_ns,mode
    preview = received is None
    if preview:
        received = tapes(*args)
    else:
        prepare(*args[:6])
    require(type(received) in (list,tuple) and len(received)==3, 'expected no reply, selected, opposite')
    ticks = len(selected)//WIDTH
    clock = schedule(ticks,handoff,roundtrip_ns,mode)
    due = handoff+clock['required']
    until = handoff+window
    for arm,tape in enumerate(received):
        validate(tape)
        require(len(tape)==len(selected), 'budget changed')
        for t in range(ticks):
            i = t*WIDTH
            reply = (selected,selected,opposite)[arm]
            if handoff<=t<until and (not arm or t<due):
                j = (handoff-1 if policy=='last' else t)*WIDTH+24
                grip = (selected if policy=='last' else skill)[j:j+4]
            else:
                grip = reply[i+24:i+WIDTH]
            require(tape[i:i+WIDTH]==selected[i:i+24]+grip, f'wrong {ARMS[arm]} tick {t+1}')
    remaining = max(0,until-due)
    changes = [sum(tape[i:i+WIDTH]!=received[0][i:i+WIDTH] for i in range(0,len(tape),WIDTH))
               for tape in received[1:]]
    require((received[1]!=received[2])==(remaining>0) and max(changes)<=remaining, 'invalid contrast')
    return dict(preview=preview, policy=policy, mode=mode, handoff=handoff, window=window,
                ticks=ticks, roundtrip_ns=roundtrip_ns, required=clock['required'],
                task_ticks_left=clock['remaining'], authority_ticks_left=remaining,
                first_authorized_tick=(due+1 if remaining else None),
                status=('active' if remaining else 'slot_expired' if due<ticks else 'task_expired'),
                changed_vs_no_reply=changes, sources=[sha(y) for y in args[:3]], delivered=[sha(y) for y in received])


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('sources',nargs=3,type=Path,help='selected, opposite, skill: little-endian float32 [ticks,7]')
    cli.add_argument('--received',nargs=3,type=Path,help='no reply, selected, opposite (independent recordings)')
    cli.add_argument('--handoff',type=int,required=True)
    cli.add_argument('--window',type=int,required=True)
    cli.add_argument('--policy',choices=POLICIES,required=True)
    cli.add_argument('--roundtrip-ns',type=int,required=True)
    cli.add_argument('--mode',choices=MODES,required=True)
    a = cli.parse_args()
    def read(path):
        require(path.is_file() and 0<path.stat().st_size<=100000*WIDTH, 'bad tape file')
        return path.read_bytes()
    print(json.dumps(audit(*map(read,a.sources),a.handoff,a.window,a.policy,a.roundtrip_ns,a.mode,
                           received=list(map(read,a.received)) if a.received else None),sort_keys=True))
