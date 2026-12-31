"""Offline, simulator-free recount of matched visual Direct / Specialist / Hybrid trials."""
import argparse
from functools import lru_cache
import gzip
from itertools import permutations, combinations
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE),str(HERE.parent/'codex-373-atlas-distractor-alignment')]
import read373 as scene
from read373 import task
import fit374 as training
from fit374 import enc,f,file_sha,need,pin,policy,prior,read,save,sha,valid

FIT = '307c925ad1a172dbfb74195c5bc570d3e0fcf534660ae9589a4807c8f6f187b2'
GATE = '771aecfd78ff14d57c288c8652046d17b69eba8a367e82dbd94076f01c5f3484'
QUAL = '7a1630340ecae639880c2546168690a5292de3d3b000bf990df7442d285bcbf3'
PROTOCOL = 'calibrated-one-look-triad-v1'
MODES = ('direct','skill','hybrid')
ORDERS = tuple(permutations(MODES))
PHASES = dict(pilot=(0,12),main=tuple(range(1,8)),study=(8,9,10,11,13,14,15))
N,LIMIT = task.TICKS,task.WALL_NS


def packed(path,value):
    with path.open('xb') as dst:
        dst.write(gzip.compress(enc(value)+b'\n',mtime=0))


@lru_cache(None)
def motors():
    return prior.fit()


def motor_digest(branch,slot):
    need(type(branch) is int and branch in range(2) and type(slot) is int and slot in range(16),'bad head')
    return motors()['heads'][3*slot+branch]['proposal']


def mixtures(blob):
    table = {}
    for b in range(2):
        branch,bank = policy.select(blob,int(motors()['means'][b]))
        blocks = [bank[t:t+f.SPAN] for t in range(0,len(bank),f.SPAN)]
        need(branch==b and [sha(x) for x in blocks]==[motor_digest(b,i) for i in range(16)],'wrong layout')
        for d,x in enumerate(blocks):
            for s,y in enumerate(blocks):
                if d==s or s//4!=d//4:
                    continue
                delta = [t for t in range(N) if x[t*28:t*28+28]!=y[t*28:t*28+28]]
                need(delta and delta[0]<223,'indistinguishable prefix')
                table[f'{b}:{d}:{s}'] = dict(delta=delta,hashes=[sha(y[:t*28]+x[t*28:]) for t in range(223,256)])
    need(len(table)==96,'missing splice')
    return table


@lru_cache(None)
def sealed():
    return read(HERE/'mix.json.gz')


def sites(i,j):
    need(type(i) is int and 0<=i<16 and type(j) is int and j in (0,1),'wrong role')
    return ORDERS[(2*i+j)%6]


def ordered(ids):
    return [(i,j,side) for i in ids for j in (0,1) for side in sites(i,j)]


def key(i,j,side):
    need(side in MODES,'unknown path')
    return pin([PROTOCOL,FIT,GATE,QUAL,task.generate(i,j)[0]['request'],side])


def plan():
    fit = training.inspect()
    need(pin(fit)==FIT and training.enroll(read(HERE/'gate.json'))==GATE,'fit or model drift')
    _,stats = scene.all_docs()
    need(pin(stats)==QUAL and sorted(sum(PHASES.values(),()))==stats['eligible']==list(range(16)),
         'qualification drift')
    phases = {p:[key(*t) for t in ordered(ids)] for p,ids in PHASES.items()}
    need(len({k for keys in phases.values() for k in keys})==96,'duplicated key')
    return dict(protocol=PROTOCOL,model=GATE,fit=FIT,eligibility=QUAL,phases=phases,ticks=N,wall_ns=LIMIT,
                hz=20,margin_lt=2,mixtures=pin(sealed()),sources={n:file_sha(HERE/n) for n in
                ('read374.py','run374.py')})


def lock():
    p = plan()
    need(enc(p)==enc(read(HERE/'plan.json')),'changed registration')
    return pin(p)


def initial(i,j):
    return scene.all_docs()[0][i]['screens'][j]


def grant(mode,margin,z):
    need(mode in MODES and type(z) is list and len(z)==N and all(type(v) is int and abs(v)<3000000 for v in z),
         'bad writer telemetry')
    if mode=='skill':
        return N,None
    if mode=='hybrid' and margin<2:
        for t in range(223,256):
            why = policy.prev.withdraw(z[:t+1])
            if why:
                return t,why
        raise ValueError('missing handback')
    return 0,None


def endpoint(r,text,x,brain):
    extra = {'prompt','tokens','length'} if brain else set()
    need(set(r)=={'head','branch','packet','logits','compute_ns','commands','margin'}|extra and
         valid(r['packet']) and type(r['compute_ns']) is int and 0<r['compute_ns']<LIMIT,'bad proposal')
    q,margin = policy.prev.choice(r['logits'])
    target = text.removeprefix('slide only the ').split(' without lifting it ',1)[0]
    expected = 4*policy.prev.TARGETS.index(target)+q
    need(type(x) is int and abs(x)<3000000 and r['branch']==f.route(x,motors()['means']) and
         r['head']==expected and type(r['margin']) is float and r['margin']==margin and
         r['commands']==motor_digest(r['branch'],r['head']),'invalid selector, motor or sensor')
    if brain:
        need(valid(r['tokens']) and type(r['length']) is int and r['length']>0 and
             r['prompt']==sha(policy.prev.CUE.format(text).encode()),'wrong visual prompt')
    return dict(r,compute_ns=0)


def splice(d,s,back):
    need(type(back) is int and (back in (0,N) or 223<=back<=255) and d['branch']==s['branch'] and
         d['head']//4==s['head']//4,'illegal merge')
    if d['head']==s['head']:
        return d['commands'],[]
    cell = sealed()[f"{d['branch']}:{d['head']}:{s['head']}"]
    expected = d['commands'] if back==0 else s['commands'] if back==N else cell['hashes'][back-223]
    return expected,cell['delta']


def truth(job):
    target = job['semantic'][0]
    x,y,_ = job['zones_mm']['slot_'+target]
    return 4*policy.prev.TARGETS.index(task.atlas.label(target))+2*(y>0)+(x>-125)


def timing(clock,d,s):
    need(type(clock) is list and len(clock)==5 and all(type(k) is int and k>0 for k in clock),'missing timings')
    total,capture,first,second,execution = clock
    need(total==capture+first+second+execution<LIMIT and first>=d['compute_ns'] and second>=s['compute_ns'],
         'unaccounted time or timeout')


def verify_arm(row,i,j,side):
    job = task.generate(i,j)[0]
    ref = initial(i,j)
    start = ref['start']
    k = key(i,j,side)
    need(set(row)=={'key','front','reads','x','brain','skill','clock','z','owner','motion','chain','replay','replay_ns'}
         and row['key']==k and type(row['reads']) is int and row['reads']==1 and
         row['front']==ref['rgb']['agentview'],'wrong key, camera or read count')
    d,s = row['brain'],row['skill']
    endpoint(d,job['instruction'],row['x'],True)
    endpoint(s,job['instruction'],row['x'],False)
    need(d['packet']==s['packet'],'unmatched inputs')
    timing(row['clock'],d,s)
    back,reason = grant(side,d['margin'],row['z'])
    expected,delta = splice(d,s,back)
    m = row['motion']
    need(row['owner']=='S'*back+'B'*(N-back) and m['commands']==expected and len(row['chain'])==N and
         all(valid(a) for a in row['chain']) and pin(row['chain'])==m['states'] and
         row['replay']==pin([row['x'],row['z'],m]),'changed control, handback, states or replay')
    receipt = dict(key=k,motion=m,wall_ns=row['clock'][0],replay_ns=row['replay_ns'],replayed=pin(m))
    judged = scene.old.audit.recount_arm(receipt,k,start,scene.ARMS[j])
    score = judged[j]
    selected = s['head'] if back else d['head']
    actual = truth(job)
    return dict(index=i,role=j,side=side,surface=job['room'],target=job['semantic'][0],truth=actual,
                brain=d['head'],skill=s['head'],selected=selected,matched=selected==actual,writer_ticks=back,
                requested=d['margin']<2,granted=side=='hybrid' and back>0,reason=reason,
                changed_from_direct=expected!=d['commands'],changed_from_skill=expected!=s['commands'],
                first_change=delta[0] if delta and back else None,
                contact_before_return=bool(m['signals'][back-1][12]) if reason else None,
                touched=score['first_target'] is not None,protected=score['other_ticks']>0,
                strict=score['strict'],low_impact=score['low_impact'],swapped=judged[1-j]['strict'],
                relation=score['relation20'],released=score['released20'],lost=score['lost_at_end'],
                signed_um=score['final_target_error_um']*(1 if (start['gap_um']>0)==(j==0) else -1),
                first_target=score['first_target'],first_strict=score['first_strict20'],margin=d['margin'],
                control_ns=row['clock'][0],capture_ns=row['clock'][1],brain_wait_ns=row['clock'][2],
                skill_wait_ns=row['clock'][3],execution_ns=row['clock'][4],replay_ns=row['replay_ns'],
                sim_us=m['sim_us'])


def triad(rows,i,j):
    need(len(rows)==3,'partial comparison')
    by_mode = dict(zip(sites(i,j),rows,strict=True))
    verdicts = [verify_arm(by_mode[m],i,j,m) for m in MODES]
    for name in ('brain','skill'):
        need(len({pin(dict(r[name],compute_ns=0)) for r in rows})==1,'proposals changed across arms')
    need(len({r['x'] for r in rows})==1,'different x')
    _,delta = splice(rows[0]['brain'],rows[0]['skill'],0)
    for a,b in combinations(MODES,2):
        u,v = by_mode[a],by_mode[b]
        first = next((t for t in delta if u['owner'][t]!=v['owner'][t]),N)
        m,n = u['motion'],v['motion']
        need(u['z'][:first+1]==v['z'][:first+1] and m['signals'][:first]==n['signals'][:first] and
             u['chain'][:first]==v['chain'][:first] and (m['commands']==n['commands'])==(first==N),
             'physical prefix drift')
        if first==N:
            need(enc(dict(m,key=''))==enc(dict(n,key='')),'same commands different motion')
    return verdicts


def aggregate(rows,ids):
    need(len(rows)==6*len(ids),'wrong panel length')
    results = []
    for offset,i in enumerate(ids):
        group = rows[6*offset:6*offset+6]
        need(len({r['x'] for r in group})==1,'mismatched reset reading')
        for j in (0,1):
            results.append(triad(group[3*j:3*j+3],i,j))
    totals = {}
    for k,m in enumerate(MODES):
        chosen = [x[k] for x in results]
        totals[m] = {name:sum(r[name] for r in chosen) for name in
                     ('strict','low_impact','matched','protected','touched','swapped','granted','changed_from_direct')}
    return dict(records=pin(rows),decisions=pin(results),episodes=len(rows),requests=len(results),totals=totals),results


def verify(phase):
    doc = read(HERE/(phase+'.json.gz'))
    need(set(doc)=={'phase','plan','records','summary'} and doc['phase']==phase and doc['plan']==lock() and
         enc(aggregate(doc['records'],PHASES[phase])[0])==enc(doc['summary']),'tampered evidence')
    return doc


def permit(phase):
    need(phase in PHASES,'unregistered release')
    earlier = list(PHASES)[:list(PHASES).index(phase)]
    return dict(phase=phase,plan=lock(),previous=[pin(verify(k)) for k in earlier],
                keys=[key(*t) for t in ordered(PHASES[phase])])


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument('--freeze',type=Path)
    mode.add_argument('--release',choices=PHASES)
    mode.add_argument('--verify',choices=PHASES)
    opt = cli.parse_args()
    if opt.freeze:
        _,bank = training.inspect(opt.freeze.resolve())
        packed(HERE/'mix.json.gz',mixtures(bank))
        save(HERE/'plan.json',plan())
    print('plan',lock())
    if opt.release:
        need(not (HERE/(opt.release+'.json.gz')).exists(),'closed')
        order = permit(opt.release)
        save(HERE/'release.json',order)
        print('permit',pin(order),len(order['keys']))
    if opt.verify:
        doc = verify(opt.verify)
        print(pin(doc),doc['summary'])
