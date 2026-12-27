"""Trusted coordinator and receipt verifier. No pixels or free-form outputs are retained."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import json
import os
from pathlib import Path
import subprocess

from live150 import bank, encode, label, live, need, r, sha, skill
import exam131 as prior

GRID = '6166c94f810a779155b7002f8b540f0ca06588def28c7ea7361926622b151f35'
PARENT = '4f10c710200df4fb5e2000d544ae6a5573439ea25a1667163ecca3644537c6db'
MODE = 'alias'


def grid():
    specs = [label(i)[0] for i in range(20)]
    need(sha(encode(specs))==GRID and prior.checked()==PARENT and len({s['key'] for s in specs})==20,
         'unregistered pilot, source or transfer')
    return specs


def context(slot,choices):
    spec,case = label(slot)
    index = spec['branch']
    need(choices in ([],['RETRY'],['RETRACT']),'not an admitted history')
    jobs,leaves = bank.reference()
    view = leaves[index+int(choices==['RETRY'])]['views'][2+len(choices)]
    return case.meta(jobs[index]['tools']+choices,view['opening']),view


def authorize(slot,choices,packet):
    k,_,rgb = live.wire.unpack(packet)
    meta,view = context(slot,choices)
    need(k==meta['stage'] and live.rgb_pins(rgb)==view['rgb'] and packet==live.wire.pack(meta,rgb),
         'changed view, privileged field, history or question')
    return k,prior.model.prompt(meta,MODE)


def check_terminal(p):
    f = p['final']
    count = len(p['calls'])
    if f is None:
        need(count<=1 and not p['end'].startswith('terminal_'),'missing terminal receipt')
        return
    need(set(f)==set('status choice frame delivered sensor_ns control_ns elapsed_ns reply_interval_ns '
                     'other_terminal_ns wall_reached'.split()),'unregistered declaration field')
    status = f['status']
    total = p['wall_ns']
    parts = [f[k] for k in ('control_ns','sensor_ns','reply_interval_ns','other_terminal_ns')]
    need(p['ticks']==f['frame']==280 and p['received']==168 and f['elapsed_ns']==sum(parts)==total
         and all(type(t) is int and t>=0 for t in parts) and 0<f['control_ns']<r.LIMIT
         and f['wall_reached'] is (total>=r.LIMIT) and p['end']=='terminal_'+status,
         'terminal clock or frame mismatch')
    need(count>=1 and p['calls'][0]['returned_ns']<=f['control_ns'],'control wait outside control')
    if status=='sensor_expired':
        need(168<=p['requests']<=170 and f['delivered']==f['reply_interval_ns']==0 and count==1,
             'partial bundle was used')
    else:
        need(p['requests']==170 and f['delivered']==2,'missing terminal pair')
        if status=='not_received':
            need(count==1,'missing call already sent')
        else:
            need(count==2 and p['calls'][1]['started_ns']>=total-f['reply_interval_ns'],
                 'terminal call outside reply interval')
            choice = p['calls'][1]['reply']['choice']
            expected = 'reply_expired' if total>=r.LIMIT else ('invalid' if choice=='INVALID' else 'received')
            need(status==expected,'reply status changed')
    need(f['choice']==(p['calls'][1]['reply']['choice'] if status=='received' else None),
         'unreceived or substituted declaration')


def check_motion(spec,p):
    need(set(p)==set('ticks end decision reference wall_ns final calls prefix direct grants returns wait_ns '
                     'requests captures hits received views'.split()),'unexpected controller fields')
    n,d,q,wall = (p[k] for k in ('ticks','received','requests','wall_ns'))
    end,mode = p['end'],spec['camera']
    need(all(type(p[k]) is int and p[k]>=0 for k in ('reference','ticks','received','requests','wall_ns',
         'captures','hits','wait_ns','grants','returns','direct')) and n<=280 and d<=168 and d<=q<=170
         and p['captures']==r.capture_counts(q,mode) and p['hits']==q-p['captures'],'sensor or control counts')
    need((wall<r.LIMIT)==(end in ('terminal_received','terminal_invalid','invalid_recovery')),
         'deadline changed')
    if p['final'] is None:
        if end=='sensor_expired':
            need(n<280 and n%10==0 and d//6==n//10 and q-d in (0,1),'invalid sensor cutoff')
        elif end in ('invalid_recovery','recovery_expired'):
            need(n==240 and d==q==150,'wrong hand-back frame')
        else:
            need(end in ('issue_expired','actuation_expired') and q==d and d%6==0 and 6<=d<=168
                 and 0<=n-(d//6-1)*10<=(10 if end=='actuation_expired' else 0),'bad cutoff')
    i = spec['branch']+int(p['decision']=='RETRY')
    need(p['reference']==i,'unselected control reference')
    job,leaf = [a[i] for a in bank.reference()]
    expected = sum(r.writer(job,t)=='skill' for t in range(0,n,10))
    empty = int(end=='actuation_expired' and n==(d//6-1)*10 and r.writer(job,n)=='skill')
    need(expected<=p['grants']==p['returns']<=expected+empty and
         p['direct']==sum(r.writer(job,t)=='direct' for t in range(n)),'missing hand-back or direct ticks')
    prefix = p['prefix']
    need(set(prefix)==set(r.reference(i)) and all(r.valid_digest(v) for v in prefix.values()) and
         (n!=280 or prefix==r.reference(i)), 'changed state or action evidence')
    if str(n) in job['prefixes']:
        need([prefix['commands'],prefix['states']]==job['prefixes'][str(n)],'wrong partial state')
    need(len(p['views'])==r.capture_counts(d,'cache') and all(r.valid_digest(v) for v in p['views']),
         'missing control views')
    for tick,view in zip(live.TICKS,leaf['views'],strict=True):
        for cam,h in enumerate(view['rgb']):
            j = 2*(tick//10)+cam
            if j<len(p['views']):
                need(p['views'][j]==(r.BLACK if tick==140 and cam==0 else h),'wrong control image')


def check(slot,item,gate_pin):
    doc = item['physics']
    spec = label(slot)[0]
    need(set(item)=={'physics','queries','gate'} and item['gate']==gate_pin and
         set(doc)=={'spec','primary','replay'} and encode(doc['spec'])==encode(spec),'substituted receipt')
    p = doc['primary']
    check_motion(spec,p)
    cs,end = p['calls'],p['end']
    need(len(cs)==len(item['queries'])<=2 and (not cs or p['received']>=150),'call without observation')
    previous = 0
    choices = []
    for q,c in zip(item['queries'],cs,strict=True):
        meta,view = context(slot,choices)
        k = meta['stage']
        a,b,t = c['started_ns'],c['returned_ns'],c['wait_ns']
        need(all(type(v) is int for v in (a,b,t)) and previous<=a<b<=p['wall_ns'] and a<r.LIMIT and b-a==t
             and encode(c)==encode(dict(stage=k,**view,reply=q['reply'],started_ns=a,returned_ns=b,wait_ns=t)),
             'overlapping call, unregistered view or reply')
        prior.verify_call(q,k,c['reply']['query'],prior.model.prompt(meta,MODE),MODE)
        need(0<q['reply']['ms']*1e6<=t,'model time outside host wait')
        previous = b
        choices.append(q['reply']['choice'])
    if end=='invalid_recovery':
        need(choices==['INVALID'],'not an invalid recovery')
    if end=='recovery_expired' or p['received']<150 or end=='invalid_recovery':
        need(p['decision'] is None and p['ticks']<=240,'unauthorized post-deadline motion')
    else:
        need(choices and choices[0] in live.wire.OPTIONS[2] and p['decision']==choices[0]
             and cs[0]['returned_ns']<r.LIMIT,'missing or late hand-back choice')
    need(p['wait_ns']+sum(c['wait_ns'] for c in cs)<=p['wall_ns'],'double-counted waits')
    check_terminal(p)
    need(doc['replay']==dict(full=r.reference(p['reference']),arms=[dict(ticks=p['ticks'],prefix=p['prefix'])]),
         'independent replay mismatch')


def check_pair(first,second):
    a,b = (x['physics']['primary'] for x in (first,second))
    same = a['reference']==b['reference']
    count = min(len(a['views']),len(b['views']),56 if same else 50)
    need(a['views'][:count]==b['views'][:count],'fan-out differs at shared ticks')
    if a['ticks']==b['ticks'] and (same or a['ticks']<=240):
        need(a['prefix']==b['prefix'],'unequal motion at same time')
    for i,(x,y) in enumerate(zip(a['calls'],b['calls'])):
        if i==0 or same:
            need(x['reply']['query']==y['reply']['query'],'different shared question')


def verify(doc,start):
    grid()
    need(start in (0,4) and set(doc)=={'gate','rows'} and len(doc['rows'])==(4 if start==0 else 16),
         'wrong split')
    prior.verify_gate(doc['gate'])
    pin = sha(encode(doc['gate']))
    for slot,item in enumerate(doc['rows'],start):
        check(slot,item,pin)
        if slot%2:
            check_pair(doc['rows'][slot-start-1],item)
    return sha(encode([item['physics'] for item in doc['rows']]))


@contextmanager
def physics(argv,slots):
    need(type(argv) is list and argv and all(type(x) is str for x in argv),'trusted argv required')
    with ThreadPoolExecutor(max_workers=1) as pool, subprocess.Popen(
            argv,stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
        def exchange(value=None):
            if value is not None:
                msg = encode(value)
                need(len(msg)<4096,'oversized control message')
                proc.stdin.write(msg+b'\n')
                proc.stdin.flush()
            line = pool.submit(proc.stdout.readline,526001).result(timeout=300)
            need(line.endswith(b'\n') and len(line)<=526000 and line==encode(json.loads(line))+b'\n',
                 'missing or malformed physics reply')
            return line[:-1]
        try:
            need(exchange()==encode([label(i)[0] for i in slots]),'wrong physics roster')
            yield exchange
            proc.stdin.write(b'"end"\n')
            proc.stdin.close()
            need(proc.wait(timeout=45)==0,'unclean physics exit')
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()


def session(slot,exchange,infer,gate_pin):
    queries,choices = [],[]
    packet = exchange(slot)
    while 'meta' in json.loads(packet):
        k,text = authorize(slot,choices,packet)
        result = infer(prior.model.pack(packet,MODE))
        prior.verify_call(result,k,sha(packet),text,MODE)
        queries.append(result)
        choices.append(result['reply']['choice'])
        packet = exchange(result['reply'])
    item = dict(physics=json.loads(packet),queries=queries,gate=gate_pin)
    check(slot,item,gate_pin)
    return item


def save(path,value):
    with path.open('xb') as out:
        out.write(encode(value)+b'\n')
        out.flush()
        os.fsync(out.fileno())


def run(root,model_argv,physics_argv,*,phase,pilot_pin=None):
    """Start once. Transfer requires the same archived pilot on both trusted sides."""
    specs = grid()
    if phase=='pilot':
        need(pilot_pin is None,'unexpected pilot pin')
        root.mkdir()
        slots = range(4)
    else:
        need(phase=='transfer' and r.valid_digest(pilot_pin) and {p.name for p in root.iterdir()}==
             {'pilot.gate','pilot.complete',*(f'{i}.json' for i in range(4))},'incomplete or used pilot')
        pilot = dict(gate=skill.read(root/'pilot.gate'),rows=[skill.read(root/f'{i}.json') for i in range(4)])
        need(sha(encode(pilot))==pilot_pin and skill.read(root/'pilot.complete')==verify(pilot,0),
             'pilot evidence changed')
        slots = range(4,20)
    rows = []
    with prior.old.peer(model_argv,inference=True) as (gate,infer):
        gate_pin = sha(encode(gate))
        save(root/(phase+'.gate'),gate)
        with physics(physics_argv,slots) as exchange:
            for slot in slots:
                pending = root/f'{slot}.pending'
                save(pending,specs[slot])
                item = session(slot,exchange,infer,gate_pin)
                if slot%2:
                    check_pair(rows[-1],item)
                save(root/f'{slot}.json',item)
                rows.append(item)
                pending.unlink()
                p = item['physics']['primary']
                print(slot,specs[slot]['camera'],p['ticks'],p['end'],p['wall_ns'],p['decision'],
                      [c['reply']['choice'] for c in p['calls']],flush=True)
    doc = dict(gate=gate,rows=rows)
    pin = verify(doc,slots.start)
    save(root/(phase+'.complete'),pin)
    print(phase,'local',sha(encode(doc)),'physics',pin,flush=True)
    return doc
