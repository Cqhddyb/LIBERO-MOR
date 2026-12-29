"""Validate released command and event commitments without loading a simulator."""
import gzip
from hashlib import sha256
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'codex-268-rua-motion-channel-factorial'))
import audit268 as axes
from audit268 import OLD,card,old,quality,digest,need,read,valid

PLAN = '636d3612ab8213d8711108377727fcbb0bd5ab0b6a6ac8086bc845af525bb3c3'
PILOT = '5997f9641c8f64da31e662906eb0d5e9a89b5242b98845d52f709de0dcba446c'
REST = 'e0d52b7389ff844b30be18852fa2b5b4cc8f72a540d917dcec7836036b47dbad'
KINDS = ('command','privileged')


def load(stem,stamp):
    path = HERE/(stem+'.json.gz')
    need(valid(stamp) and not path.is_symlink() and path.is_file(),'unsealed or indirect input')
    raw = gzip.decompress(path.read_bytes())
    rows = json.loads(raw,object_pairs_hook=old.unique)
    need(raw.endswith(b'\n') and stamp==sha256(raw[:-1]).hexdigest()==digest(rows),'changed record')
    return rows


def bind(plan,entries,original):
    need(digest(plan)==PLAN and plan['history']==old.PLAN and plan['axes']==axes.PLAN and
         (plan['steps'],plan['hz'],plan['pilot'])==(280,20,4),'changed assignment')
    controls = axes.load('plan.json.gz',axes.PLAN)['jobs']
    axes.bind(controls,entries)
    history = {j['commands'] for j in controls}|{t[k] for _,_,t in entries for k in ('original','q127','q7')}
    groups = read(OLD/'plan.json')['groups']
    motions,pilot = {},{}
    for k,j in enumerate(plan['paths']):
        i = k//2
        goal,row,tape = entries[i]
        source,mode = row['source'],KINDS[k%2]
        need((j['row'],j['source'],j['slot'],j['parent'],j['mode'])==(i,source,tape['slot'],row['parent'],mode)
             and all(valid(j[n]) for n in ('prefix','gripper','states','commands')),'unbound path')
        p = original[i]
        t = j['trigger']
        need(t is None or type(t) is int and 6<=t<=280,'bad trigger')
        if mode=='privileged':
            need(t==p['process']['terminal']['strict_first'],'incorrect judge trigger')
        elif t is not None:
            segments = p['process']['close_segments']
            need(segments and segments[0]+3<=t and (len(segments)<2 or t<segments[1]),'opening without closure')
        if t in (None,280):
            need('key' not in j and j['reuse']==digest(p)==row['physical'] and j['states']==p['states_sha256']
                 and j['prefix']==j['commands']==tape['original'],'unmatched continuation')
            continue
        key = digest(dict(schema='rua-suffix-actions-v1',reset=groups[i//2]['reset'],goal=goal,
                          commands=j['commands'],ticks=280))
        need('reuse' not in j and key==j['key'] and key not in motions and j['commands'] not in history,'duplicate path')
        history.add(j['commands'])
        pilot.setdefault((source,mode),key)
        motions[key] = j
    order = sorted(motions,key=lambda key:key not in pilot.values())
    need(len(plan['paths'])==252 and len(order)==126 and len(pilot)==4 and order==plan['order'],'unbalanced plan')
    return [motions[k] for k in order]


def one(index,j,receipt,ref,goal):
    p = receipt['physical']
    tag = dict(plan=PLAN,index=index,key=j['key'])
    t = j['trigger']
    event = dict(start=0,end=t,limit=280,remaining=280-t,returned=True,can_act=True,reason='completed')
    host = dict(skill=t,direct=280-t,event=event,stale_refused=True)
    need(set(receipt)=={'ticket','physical','prefix','first_state_change','host','replay'} and
         digest(tag)==digest(receipt['ticket']) and digest(host)==digest(receipt['host']) and
         receipt['prefix']==j['states'] and digest(p)==receipt['replay'] and p['commands_sha256']==j['commands']
         and valid(p['states_sha256']) and valid(p['end']) and p['actuation'] is p['endpoint']['language'] is None,
         'authorization, motion or replay mismatch')
    change = receipt['first_state_change']
    need((change is None)==(p['states_sha256']==ref['states_sha256']) and
         (change is None or type(change) is int and t<change<=280) and
         (change is not None or p['end']==ref['end']),'state change at or before the grant boundary')
    old_proc,new_proc = ref['process'],p['process']
    quality.events(new_proc)
    a,b = old_proc['terminal'],new_proc['terminal']
    need(b['goal_maintained'] is p['endpoint']['predicates'][goal] and
         (t<10 or ref['pretrigger']==p['pretrigger']),'wrong predicate or initial event')
    for name in ('touch_first','grasp_first','strict_first','relaxed_first','goal_first'):
        need(a[name]==b[name] or all(x is None or x>t for x in (a[name],b[name])),'event preceded intervention')
    for field in ('stable_grips','close_segments'):
        def prefix(proc):
            table = proc[field] if field=='stable_grips' else {'closes':proc[field]}
            return {k:[x for x in starts if x<=t] for k,starts in table.items()}
        need(prefix(old_proc)==prefix(new_proc),'grip or close drift')
    if j['mode']=='privileged':
        need(b['strict_first']==t,'judge not synchronized')
    else:
        need(len(new_proc['close_segments'])==1,'unexpected closure after opening')
    return p


def evidence():
    entries = old.roster()
    need(digest([old.CONTROL,old.PILOT,*card.SHARDS])==card.BINDING,'unbound baseline')
    controls = old.accepted(OLD,card.SHARDS)
    base = [controls[i]['f32']['physical'] for i in range(126)]
    plan = load('plan',PLAN)
    jobs = bind(plan,entries,base)
    first = load('pilot',PILOT)
    need(len(first)==4,'wrong lead group')
    if REST is None:
        need(not (HERE/'rest.json.gz').exists(),'unverified result')
        records = first
    else:
        records = first+load('rest',REST)
        need(len(records)==126,'incomplete panel')
    paths = {}
    for k,rec in enumerate(records):
        j = jobs[k]
        i = j['row']
        paths[j['key']] = one(k,j,rec,base[i],entries[i][0])
    return plan,base,paths,records


if __name__=='__main__':
    _,_,paths,records = evidence()
    print('verified',len(paths),digest(records),'score: none')
