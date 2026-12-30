"""Check early stops on the actual external interface. Never award a task score to this fixture."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import vla_diag_rua_tabletop_participant as entry
from vla_diag_rua_tabletop_participant import h, wire, need, pin, bridge

HERE = entry.SHARED/'codex-326-rua-return-smoke'
VERSION = 'tabletop-two-return-abstention-v1'
GRANTS = dict(positions=16,maximum_blocks=48,first_invalid=8,second_invalid=8,unissued_after_invalid=24,
              issued=24,returned_on_tick=24,by_boundary=[16,8,0],complete_paths=0)


def program():
    return (HERE/'stop326.py').read_bytes().replace(b'\r\n',b'\n')


def plan():
    digest = h.sha(program())
    return entry.make_plan(pin([VERSION,digest]),digest)


def expected(q):
    return (['true','INVALID'],['INVALID']) if q['goal'][1]=='r' else (
            ['true','false','INVALID'],['true','INVALID'])


def stopped(q,events,decisions):
    calls = [c for e in events for c in e['calls']]
    inner,outer = expected(q)
    need([c['answer'] for c in calls]==inner and [d['value'] for d in decisions]==outer and
         [c['name'] for c in calls]==['location','intent','second_to_basket'][:len(inner)] and
         len(events)==len(outer) and [len(e['calls']) for e in events]==[2,1][:len(outer)],
         'wrong stop, retry, missing exchange or post-stop action')
    return len(outer)


def exercise():
    """Real local subprocess, no physics. Distinct dummy views, same first observation under opposite goals."""
    n = questions = 0
    keys = Counter()
    with wire.worker([sys.executable,'-B','-I','-S',str(HERE/'stop326.py')],15) as ask:
        for q,_,_ in entry.inputs():
            user = h.instruction(q['objects'],q['goal'])
            events,decisions = [],[]
            for j,field in enumerate(bridge.host.FIELDS):
                v = q['index']//2+16*j
                rgb = bytes([v])*bridge.packet.SIZE+bytes([v+80])*bridge.packet.SIZE
                line = wire.payload(bridge.host.prompt(user,field),rgb)
                reply,event = bridge.bridge(line,ask,'composed','direct')
                value = wire.parse_reply(reply,event['host'])
                decisions.append(dict(value=value))
                events.append(event)
                keys.update(c['question'] for c in event['calls'])
                if value=='INVALID':
                    break
            questions += stopped(q,events,decisions)
            n += 1
    need((n,questions,len(keys),sum(keys.values()))==(16,24,32,40),'unexpected synthetic exchange counts')
    return dict(synthetic=True,physics=False,model=False,score=None,outer=questions,calls=40,distinct=32,
                plan=pin(plan()))


def freeze(folder):
    need(folder.is_absolute() and folder.parent.resolve(strict=True)==folder.parent,'real absolute parent required')
    root = folder/'trial'
    peer = folder/'stop326.py'
    folder.mkdir(mode=0o700)
    with peer.open('xb') as f:
        f.write(program())
    peer.chmod(0o500)
    p = entry.freeze(plan()['config']['participant'],peer)
    need(p==plan(),'changed executable')
    root.mkdir(mode=0o700)
    wire.save(root/'plan.json',p)
    return pin(p)


def verify(doc,lock,seal):
    need(lock==pin(plan()) and pin(doc)==seal,'unexpected pilot, code or ledger')
    checked = entry.score(doc,lock,seal)
    need(checked['grants']==GRANTS and checked['score']['total']['n']==16,'incorrect denominator or grant count')
    for (q,_,_),row in zip(entry.inputs(),doc['records'],strict=True):
        r = row['receipt']
        n = stopped(q,row['events'],r['decisions'])
        need(r['arm'] is None and r['outcome'] is None and r['evidence'] is None and
             len(r['returns'])==n and r['simulated_us']==14_000_000*n and row['replay']['ticks']==280*n,
             'invented outcome, third grant or unearned time')
    a = checked['adapter']
    need(a['calls_by_field']==dict(location=16,intent=16,second_to_basket=8) and
         (a['outer_questions'],a['peer_calls'],checked['distinct_inner'],checked['repeated_inner'])==(24,40,32,8)
         and (checked['fresh_pair_renders'],checked['replay_pair_renders'],checked['ticks'])==(48,24,6720) and
         checked['timing']['sim']['total']==336_000_000_000,'uncounted exchange, view or clock')
    return dict(schema=VERSION,ledger=seal,plan=lock,model=False,score=None,grants=GRANTS,
                ticks=checked['ticks'],simulated_seconds=336,outer=24,calls=40,distinct=32,
                fresh_pairs=48,replayed_pairs=24,host_wait_ns=a['host_wait_ns'],
                inner_exchange_within_wait_ns=a['peer_exchange_within_wait_ns'],
                camera_including_close_ns=checked['timing']['camera_including_close_ns']['total'])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    cmds = parser.add_subparsers(dest='mode',required=True)
    cmds.add_parser('exercise')
    f = cmds.add_parser('freeze')
    f.add_argument('--out',type=Path,required=True)
    v = cmds.add_parser('verify')
    v.add_argument('--plan',required=True)
    v.add_argument('--ledger',required=True,type=Path)
    v.add_argument('--seal',required=True)
    args = parser.parse_args()
    if args.mode=='exercise':
        print(json.dumps(exercise(),sort_keys=True))
    elif args.mode=='freeze':
        print(freeze(args.out))
    else:
        print(json.dumps(verify(entry.archive(args.ledger),args.plan,args.seal),sort_keys=True))


if __name__=='__main__':
    main()
