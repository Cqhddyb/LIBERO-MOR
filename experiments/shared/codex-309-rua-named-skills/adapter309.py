"""Wrap a trusted named-action JSONL peer for the *serial* public fresh-camera host."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[2]/'scripts'))
import vla_diag_rua_named_skills as skills
from vla_diag_rua_named_skills import wire, need, pin, sha


def respond(packet, choose):
    """Example peer contract. choose(text, front, wrist) returns one skill name or INVALID."""
    text,rgb,views = skills.unpack(packet)
    j = skills.stage(text)
    answer = choose(text,rgb[:skills.SIZE],rgb[skills.SIZE:])
    skills.translate(j,answer)  # reject a wrong-stage skill, never silently substitute one
    return wire.encode(dict(question=skills.key(text,views),answer=answer))+b'\n'


def serve(peer,log):
    need(peer.is_absolute() and peer.resolve(strict=True)==peer and peer.is_file(),'absolute trusted peer required')
    with log.open('xb') as output, wire.worker([str(peer)],100) as ask:
        while line := sys.stdin.buffer.readline(530001):
            reply,event = skills.bridge(line,ask)
            output.write(wire.encode(event)+b'\n')
            output.flush()
            sys.stdout.buffer.write(reply)
            sys.stdout.buffer.flush()


def verify(rows,events):
    from vla_diag_rua_live_split import validate
    counts = Counter()
    ordered = [(r['registration'],d) for r in rows for d in r['receipt']['decisions']]
    for (reg,d),event in zip(ordered,events,strict=True):
        text = skills.prompt(validate(reg),d['field'])
        j = skills.stage(text)
        answer = event['action']
        need(skills.translate(j,answer)==d['value'] and set(event)=={'action','question','field','host','reply',
             'original','packet'} and event['question']==skills.key(text,d['rgb']) and event['field']==d['field']
             and event['original']==d['packet'] and event['reply']==d['reply'] and event['host']==d['question']
             and len(event['packet'])==64 and bytes.fromhex(event['packet']).hex()==event['packet'],
             'worker action did not match the host decision')
        counts[answer]+=1
    return dict(questions=len(ordered),actions=dict(counts),route_commitment=pin(events))


def audit(ledger,log,lock):
    import vla_diag_rua_fresh as app
    doc = app.v1.read(ledger)
    need(doc['plan']['panel'] in ('dev','transfer'),'not a participant panel')
    result = app.score(doc,lock)
    events = []
    with log.open('rb') as lines:
        for line in lines:
            obj = json.loads(line,object_pairs_hook=wire.strict_object)
            need(wire.encode(obj)+b'\n'==line,'bad route line')
            events.append(obj)
    return dict(results=result,handbacks=skills.handbacks(doc['records']),named=verify(doc['records'],events))


def demo():
    import vla_diag_rua_live_split as host
    user = 'put the soap in the wooden tray and the milk in the basket'
    rgb = bytes(skills.SIZE)+b'Z'*skills.SIZE
    seen = []
    with wire.worker([sys.executable,'-B','-I','-S',str(Path(__file__).resolve()),'fixture'],15) as ask:
        for j in (0,1):
            pkt = wire.payload(host.prompt(user,skills.FIELDS[j]),rgb)
            reply,event = skills.bridge(pkt,ask)
            need(wire.parse_reply(reply,event['host'])==('false','true')[j] and event['reply']==sha(reply),'bad echo')
            seen.append(event['action'])
    return dict(synthetic=True,actions=seen,physics=False,score=None)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    sub = cli.add_subparsers(dest='command',required=True)
    sub.add_parser('demo')
    sub.add_parser('fixture')
    wrap = sub.add_parser('serve')
    wrap.add_argument('--peer',type=Path,required=True)
    score = sub.add_parser('audit')
    score.add_argument('--ledger',type=Path,required=True)
    score.add_argument('--plan',required=True)
    for parser in (wrap,score):
        parser.add_argument('--log',type=Path,required=True)
    args = cli.parse_args()
    if args.command=='fixture':
        for skill in ('wait','basket'):
            line = sys.stdin.buffer.readline(530001)
            sys.stdout.buffer.write(respond(line,lambda *_:skill))
            sys.stdout.buffer.flush()
        need(not sys.stdin.buffer.read(1),'extra fixture input')
    elif args.command=='demo':
        print(wire.encode(demo()).decode())
    elif args.command=='serve':
        serve(args.peer,args.log)
    else:
        print(wire.encode(audit(args.ledger,args.log,args.plan)).decode())


if __name__=='__main__':
    main()
