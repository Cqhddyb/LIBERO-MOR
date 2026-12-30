"""Trusted serial 305 adapter: one or two first-return questions, then a fresh second decision.

The peer receives only text and one ordered RGB pair per call. Never query the
judge or a branch bank to supply a decision. See codex-316 for audit limits.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
import re
import sys
from time import perf_counter_ns

sys.path.insert(0,str(Path(__file__).resolve().parent))
import vla_diag_rua_live_split as host
import vla_diag_rua_named_skills as packet
import vla_diag_rua_return_probes as probe
from vla_diag_rua_named_skills import wire, need, pin, sha

VERSION = 'two-return-query-bridge-v1'
FIRST = {'retry':('retry',), 'mismatch':('mismatch',), 'composed':('location','intent')}
SECOND = 'second_to_basket'


def manifest(rule,code,participant,peer_digest):
    need(rule in FIRST and code in probe.CODES and all(host.h.valid(v) for v in (participant,peer_digest)),
         'bad participant, executable, rule or coding')
    files = [Path(x) for x in (__file__,host.__file__,packet.__file__,probe.__file__,wire.__file__)]
    return dict(schema=VERSION,rule=rule,code=code,participant=participant,peer=peer_digest,
                seconds_per_inner_exchange=50,second_prompt=SECOND,
                sources={p.name:sha(p.read_bytes().replace(b'\r\n',b'\n')) for p in files})


def freeze(rule,code,participant,peer):
    need(peer.is_absolute() and peer.resolve(strict=True)==peer and peer.is_file(),'absolute trusted peer required')
    return manifest(rule,code,participant,sha(peer.read_bytes()))


def describe(text,rule,code):
    need(rule in FIRST and code in probe.CODES, 'unknown rule or mapping')
    lines = text.split('\n')
    need(len(lines)==4 and lines[1].startswith('User: ') and lines[1].endswith('.'),'unexpected envelope')
    user = lines[1][6:-1]
    fields = [f for f in host.FIELDS if text==host.prompt(user,f)]
    need(len(fields)==1, 'unknown host question')
    field, = fields
    if field==SECOND:
        # A real, independent question about B, not NOT(intent) or the supplied goal label.
        return field,[(field,text)]
    first,sep,_ = user.removeprefix('put the ').partition(' in the ')
    need(sep and re.fullmatch('[a-z][a-z0-9 -]{0,59}',first),'missing first object')
    return field,[(k,probe.prompt(first,None if k=='location' else user,k,code)) for k in FIRST[rule]]


def decision(field,rule,code,answers):
    need(rule in FIRST and code in probe.CODES and field in host.FIELDS,'invalid task')
    expected = (SECOND,) if field==SECOND else FIRST[rule]
    need(len(answers)==len(expected) and all(v in probe.ANSWERS for v in answers),'bad response')
    if field==SECOND:
        return answers[0]  # The second question always has the original mapping.
    v = [probe.decode(a,code) for a in answers]
    if None in v:
        return 'INVALID'
    retry = v[0]!=v[1] if rule=='composed' else v[0]
    return host.VALUES[int(retry)]


def reply(key,value):
    return wire.encode(dict(question=key,answer=value))+b'\n'


def bridge(line,ask,rule,code):
    text,rgb,views = packet.unpack(line)
    need(views[0]!=views[1] and wire.payload(text,rgb)==line,'invalid views or envelope')
    field,spec = describe(text,rule,code)
    calls = []
    for name,question in spec:
        outgoing = wire.payload(question,rgb)
        key = packet.key(question,views)
        start = perf_counter_ns()
        result = ask(outgoing)
        elapsed = perf_counter_ns()-start
        value = wire.parse_reply(result,key)
        need(value in probe.ANSWERS and result==reply(key,value) and elapsed>0,'undeclared or noncanonical answer')
        calls.append(dict(name=name,question=key,packet=sha(outgoing[:-1]),answer=value,reply=sha(result),wait_ns=elapsed))
    value = decision(field,rule,code,[c['answer'] for c in calls])
    key = packet.key(text,views)
    result = reply(key,value)
    return result,dict(host=key,packet=sha(line[:-1]),field=field,views=views,calls=calls,reply=sha(result))


def serve(source,sink,log,ask,config):
    """One host conversation at a time. A failed or interrupted log cannot be overwritten."""
    seen = set()
    with log.open('xb') as out:
        out.write(wire.encode(config)+b'\n')
        out.flush()
        pending = None
        while line := source.readline(530001):
            text,_,views = packet.unpack(line)
            key = packet.key(text,views)
            field,_ = describe(text,config['rule'],config['code'])
            need(key not in seen and (pending is None)==(field==host.FIELDS[0]),'repeated or out-of-turn request')
            if pending is not None:
                need(pending==text.split('\n')[1],'different instruction on return')
            seen.add(key)
            response,event = bridge(line,ask,config['rule'],config['code'])
            pending = (text.split('\n')[1] if field!=SECOND and wire.parse_reply(response,key)!='INVALID' else None)
            out.write(wire.encode(event)+b'\n')
            out.flush()
            sink.write(response)
            sink.flush()
        need(pending is None and seen,'truncated or empty exchange')


def check_event(user,d,event,rule,code):
    """Bind each subquestion to its own actual host return, not to a previous image cache."""
    text = host.prompt(user,d['field'])
    field,spec = describe(text,rule,code)
    key = packet.key(text,d['rgb'])
    need(set(event)=={'host','packet','views','reply','calls','field'} and
         event['field']==field and event['views']==d['rgb'] and event['packet']==d['packet'] and
         event['host']==d['question']==key and event['reply']==d['reply'] and
         d['tick']==(560 if field==SECOND else 280) and type(event['calls']) is list,'host binding')
    spent = 0
    for c,(name,prompt) in zip(event['calls'],spec,strict=True):
        q = packet.key(prompt,d['rgb'])
        need(set(c)=={'name','question','packet','answer','reply','wait_ns'} and c['name']==name and
             c['question']==q and c['answer'] in probe.ANSWERS and c['reply']==sha(reply(q,c['answer'])) and
             host.h.valid(c['packet']) and type(c['wait_ns']) is int and c['wait_ns']>0,'wrong readout')
        if field==SECOND:
            need(c['packet']==d['packet'],'second request was not forwarded unchanged')
        spent += c['wait_ns']
    value = decision(field,rule,code,[c['answer'] for c in event['calls']])
    need(d['value']==value and event['reply']==sha(reply(key,value)) and type(d['wait_ns']) is int and
         spent<=d['wait_ns'], 'decision or nested time mismatch')
    return spent


def read_log(path,identity,expected):
    raw = path.read_bytes()
    need(sha(raw)==expected, 'different route log')
    lines = raw.splitlines(keepends=True)
    parsed = []
    for line in lines:
        obj = json.loads(line,object_pairs_hook=wire.strict_object)
        need(wire.encode(obj)+b'\n'==line, 'noncanonical log')
        parsed.append(obj)
    need(len(parsed)>1 and pin(parsed[0])==identity,'missing or different participant')
    cfg = parsed[0]
    need(pin(manifest(cfg['rule'],cfg['code'],cfg['participant'],cfg['peer']))==identity,'changed implementation')
    return cfg,parsed[1:]


def verify(rows,events,config):
    # Serial order only. Full ledger and physics validation are mandatory before this join.
    seen,counts = set(),Counter()
    waits = host_wait = 0
    decisions = [(host.validate(r['registration']),d) for r in rows for d in r['receipt']['decisions']]
    need(decisions, 'no actual decisions')
    for (user,d),event in zip(decisions,events,strict=True):
        need(d['question'] not in seen,'repeated outer question')
        seen.add(d['question'])
        waits += check_event(user,d,event,config['rule'],config['code'])
        host_wait += d['wait_ns']
        counts.update(c['name'] for c in event['calls'])
    return dict(identity=pin(config),evidence=pin(events),outer_questions=len(seen),peer_calls=sum(counts.values()),
                calls_by_field=dict(counts),host_wait_ns=host_wait,peer_exchange_within_wait_ns=waits,model_compute_ns=None)


def audit(ledger,plan,log,expected):
    import vla_diag_rua_fresh as fresh
    doc = fresh.v1.read(ledger)
    need(doc['plan']['panel'] in ('dev','transfer'),'participant ledger required')
    summary = fresh.score(doc,plan)
    cfg,events = read_log(log,doc['plan']['identity'],expected)
    extra = verify(doc['records'],events,cfg)
    need(summary['questions']==extra['outer_questions'],'missing exchanges')
    return dict(host=summary,adapter=extra,handbacks=packet.handbacks(doc['records']))


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    modes = cli.add_subparsers(dest='mode',required=True)
    make = modes.add_parser('identity')
    run = modes.add_parser('serve')
    check = modes.add_parser('audit')
    for sub in (make,run):
        sub.add_argument('--rule',required=True,choices=FIRST)
        sub.add_argument('--code',required=True,choices=probe.CODES)
        sub.add_argument('--participant',required=True,help='SHA-256 of the frozen model and runtime manifest')
        sub.add_argument('--peer',required=True,type=Path)
    for sub in (run,check):
        sub.add_argument('--log',required=True,type=Path)
    run.add_argument('--identity',required=True)
    check.add_argument('--plan',required=True)
    check.add_argument('--log-sha256',required=True,help='separate evaluator commitment recorded at completion')
    check.add_argument('--ledger',required=True,type=Path)
    args = cli.parse_args()
    if args.mode=='audit':
        print(wire.encode(audit(args.ledger,args.plan,args.log,args.log_sha256)).decode())
        return
    cfg = freeze(args.rule,args.code,args.participant,args.peer)
    if args.mode=='identity':
        print(pin(cfg))
        return
    need(pin(cfg)==args.identity and not args.log.exists(),'changed participant or existing log')
    with wire.worker([str(args.peer)],cfg['seconds_per_inner_exchange']) as ask:
        serve(sys.stdin.buffer,sys.stdout.buffer,args.log,ask,cfg)


if __name__=='__main__':
    main()
