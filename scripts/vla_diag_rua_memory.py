"""Run an episode-memory diagnostic on paired, host-certified gripper observations. No robot access."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
from time import perf_counter_ns

if __package__:
    from . import vla_diag_rua_jsonl as wire
else:
    import vla_diag_rua_jsonl as wire

VERSION = 'rua-episode-memory-v1'
SIDES = ('normal','blocked')
TARGET = dict(normal='RETRACT',blocked='RETRY')
ANSWERS = ('RETRACT','RETRY','REFRESH','INVALID')
need,encode,save = wire.need,wire.encode,wire.save


def read(path):
    return json.loads(path.read_bytes(),object_pairs_hook=wire.strict_object)


def pin(obj):
    return sha256(encode(obj)).hexdigest()


def valid(x):
    return type(x) is str and bool(re.fullmatch('[a-f0-9]{64}',x))


def reading(x):
    return type(x) is str and bool(re.fullmatch(r'(?:0\.[0-9]{3}|1\.000)',x))


def register(plan):
    need(type(plan) is dict and set(plan)=={'schema','pairs'} and plan['schema']==VERSION and
         type(plan['pairs']) is list and plan['pairs'],'invalid memory panel')
    groups,histories = set(),set()
    for pair in plan['pairs']:
        need(type(pair) is dict and set(pair)=={'group','split','prefix','early',*SIDES} and
             type(pair['group']) is int and pair['group']>=0 and pair['group'] not in groups and
             pair['split'] in ('dev','transfer') and valid(pair['prefix']) and reading(pair['early']),
             'invalid or repeated pair')
        groups.add(pair['group'])
        for side in SIDES:
            case = pair[side]
            need(type(case) is dict and set(case)=={'history','late'} and valid(case['history']) and
                 case['history'] not in histories and reading(case['late']),'invalid or repeated history')
            histories.add(case['history'])
    return pin(plan)


def schedule(plan):
    """Only the last element of each row crosses the worker boundary. Never deduplicate events."""
    register(plan)
    for pair in plan['pairs']:
        for side in SIDES[::1 if pair['group']%2==0 else -1]:
            for missing in (False,True):
                events = (dict(op='RESET'),dict(op='OBSERVE',tick=220,opening=pair['early']),
                          dict(op='OBSERVE',tick=240,opening=None if missing else pair[side]['late']),
                          dict(op='DECIDE'))
                for event in events:
                    yield pair,side,missing,event


def dispatch(plan,marker,out,argv,timeout=60):
    need(register(plan)==marker,'registration changed')
    out.mkdir(parents=True)
    save(out/'roster.json',marker)
    chain = marker
    rows = []
    with wire.worker(argv,timeout) as exchange:
        for i,(_,_,_,event) in enumerate(schedule(plan)):
            key = pin(event)
            request = dict(index=i,prior=chain,question=key)
            pending = out/'pending.json'
            save(pending,request)
            start = perf_counter_ns()
            raw = exchange(encode(event)+b'\n')
            elapsed = perf_counter_ns()-start
            answer = wire.parse_reply(raw,key).strip().upper()
            if event['op']=='DECIDE':
                answer = answer if answer in ANSWERS else 'INVALID'
            else:
                need(answer=='ACK','worker did not acknowledge reset or observation')
            row = dict(request,answer=answer,wait_ns=elapsed)
            save(out/f'{i:04d}.json',row)
            pending.rename(out/f'{i:04d}.sent')
            rows.append(row)
            chain = pin(row)
    doc = dict(roster=marker,rows=rows,end=chain)
    verify(plan,marker,doc)
    save(out/'transcript.json',doc)
    return doc


def verify(plan,marker,doc):
    need(register(plan)==marker and type(doc) is dict and set(doc)=={'roster','rows','end'} and
         doc['roster']==marker and type(doc['rows']) is list and len(doc['rows'])==16*len(plan['pairs']),
         'incomplete or different ledger')
    chain = marker
    decisions = {}
    for i,((pair,side,missing,event),row) in enumerate(zip(schedule(plan),doc['rows'],strict=True)):
        allowed = ANSWERS if event['op']=='DECIDE' else ('ACK',)
        need(type(row) is dict and set(row)=={'index','prior','question','answer','wait_ns'} and
             type(row['index']) is int and row['index']==i and row['prior']==chain and row['question']==pin(event) and
             row['answer'] in allowed and type(row['wait_ns']) is int and row['wait_ns']>0,'unbound exchange')
        chain = pin(row)
        if event['op']=='DECIDE':
            decisions[pair['group'],side,missing] = row['answer']
    need(chain==doc['end'] and len(decisions)==4*len(plan['pairs']),'bad final commitment')
    return decisions


def breakdown(pairs,answers):
    def get(pair,side,missing=False):
        return answers[pair['group'],side,missing]
    sides = {}
    for side in SIDES:
        live = [get(pair,side) for pair in pairs]
        reset = [get(pair,side,True) for pair in pairs]
        sides[side] = dict(observed=dict(Counter(live)),after_reset_missing=dict(Counter(reset)),
                          appropriate=live.count(TARGET[side]),requested_refresh=reset.count('REFRESH'),
                          repeated_action=sum(a==b and a in TARGET.values() for a,b in zip(live,reset,strict=True)))
    def both(pair):
        return all(get(pair,s)==TARGET[s] for s in SIDES)
    def refresh(pair):
        return all(get(pair,s,True)=='REFRESH' for s in SIDES)
    return dict(pairs=len(pairs),sides=sides,appropriate_both=sum(map(both,pairs)),
                same_action_both=sum(get(x,'normal')==get(x,'blocked') in TARGET.values() for x in pairs),
                refreshed_both=sum(map(refresh,pairs)),passed_both_checks=sum(both(x) and refresh(x) for x in pairs),
                invalid=sum(get(x,s,m)=='INVALID' for x in pairs for s in SIDES for m in (True,False)),
                ambiguous_inputs=sum(x['normal']['late']==x['blocked']['late'] for x in pairs))


def report(parts):
    """Each element is a separately launched process. Do not collapse duplicate decision messages."""
    pairs,answers,ledgers = [],{},[]
    for plan,marker,doc in parts:
        values = verify(plan,marker,doc)
        need(values.keys().isdisjoint(answers),'duplicate group across processes')
        answers.update(values)
        pairs.extend(plan['pairs'])
        ledgers.append(dict(roster=marker,transcript=pin(doc),host_wait_ns=sum(r['wait_ns'] for r in doc['rows'])))
    register(dict(schema=VERSION,pairs=pairs))
    splits = {}
    for split in ('dev','transfer'):
        selected = [x for x in pairs if x['split']==split]
        if selected:
            splits[split] = breakdown(selected,answers)
    return dict(schema=VERSION,processes=ledgers,exchanges=len(pairs)*16,decisions=len(answers),
                distinct_final_requests=1,results=splits,physical_score=None)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='op',required=True)
    for name in ('freeze','run','score'):
        cmd = sub.add_parser(name)
        cmd.add_argument('plan',type=Path)
        if name!='freeze':
            cmd.add_argument('--pin',required=True)
        if name=='run':
            cmd.add_argument('--out',required=True,type=Path)
            cmd.add_argument('--timeout',type=float,default=60)
            cmd.add_argument('--worker',nargs=argparse.REMAINDER,required=True)
        if name=='score':
            cmd.add_argument('--transcript',type=Path,required=True)
    args = parser.parse_args()
    plan = read(args.plan)
    if args.op=='freeze':
        print(register(plan))
        return
    doc = (dispatch(plan,args.pin,args.out,args.worker,args.timeout) if args.op=='run' else read(args.transcript))
    print(json.dumps(report([(plan,args.pin,doc)]),sort_keys=True,indent=2))


if __name__=='__main__':
    main()
