"""Read submitted evidence, no learner, assets, network, action tapes or simulator required."""
import argparse
from functools import lru_cache
import gzip
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from fit369 import (HERE, TEST, TRAIN, enc, file_sha, front, label, need, pin, policy, read, save, sha,
                    source, specification, task, valid)

FIT = '39073d4b3e0e98edcf1156dcc32f84235b15b6ffda00d2aae6bfb7595f78d5ec'
GATE = '3b0f883349d8090507535d823138bb4590ce4d3c46a85f8cc311a4f3a325c469'
PHASES = dict(pilot=TEST[:4],tail=TEST[4:])
N,LIMIT = task.TICKS,task.WALL_NS
MODES = ('direct','hybrid')


def packed(path,obj):
    with path.open('xb') as out:
        out.write(gzip.compress(enc(obj)+b'\n',mtime=0))


def fit_data(base):
    directory = base/('MOR-369-fit-'+fit()['fit_plan'][:12])
    bank = (directory/'motor.bin').read_bytes()
    need(len(bank)==16*policy.SPAN and sha(bank)==fit()['motor'] and
         sha((directory/'centroids.bin').read_bytes())==fit()['centroids'],'private fit drift')
    return directory,bank


@lru_cache(None)
def fit():
    record = read(HERE/'fit.json')
    need(pin(record)==FIT,'different fit')
    return record


def mix(bank):
    """Commit all possible prefix/suffix splices *before* any test inference."""
    arms = [bank[k:k+policy.SPAN] for k in range(0,len(bank),policy.SPAN)]
    need([sha(a) for a in arms]==fit()['heads'],'head order')
    out = {}
    for d,a in enumerate(arms):
        for s,b in enumerate(arms):
            if d//4!=s//4 or d==s:
                continue
            first = next(t for t in range(N) if a[t*28:t*28+28]!=b[t*28:t*28+28])
            need(first<223,'degenerate splice')
            out[f'{d}:{s}'] = dict(first=first,hashes=[sha(b[:28*t]+a[28*t:]) for t in range(223,256)])
    need(len(out)==48,'missing splice')
    return out


@lru_cache(None)
def mixtures():
    return read(HERE/'splices.json.gz')


def authority(side,margin,z):
    need(side in MODES and type(z) is list and len(z)==N and all(type(v) is int for v in z),'invalid return input')
    if side=='hybrid' and margin<2:
        for t in range(223,256):
            reason = policy.withdraw(z[:t+1])
            if reason:
                return t,reason
        raise ValueError('orphaned grant')
    return 0,None


def ordered(indices):
    for i in indices:
        for j in (0,1):
            for side in (MODES if (i+j)%2==0 else MODES[::-1]):
                yield i,j,side


def key(i,j,side):
    need(i in TEST and side in MODES,'out of scope')
    return pin(['one-look-authority-v1',FIT,GATE,task.generate(i,j)[0]['request'],side])


def plan():
    spec = specification()
    need(spec==read(HERE/'fit-plan.json') and pin(spec)==fit()['fit_plan'] and
         pin(read(HERE/'gate.json'))==GATE and not set(TRAIN)&set(TEST),'unlocked experiment')
    keys = [key(*triple) for triple in ordered(TEST)]
    need(len(keys)==len(set(keys))==92,'wrong request set')
    return dict(fit=FIT,anchor=GATE,sources={p:file_sha(HERE/p) for p in ('read369.py','run369.py')},
                protocol='one-look-authority-v1',splices=pin(mixtures()),wall_ns=LIMIT,ticks=N,hz=20,
                phases={k:[key(*triple) for triple in ordered(ids)] for k,ids in PHASES.items()})


def lock():
    p = plan()
    need(enc(p)==enc(read(HERE/'plan.json')),'changed plan')
    return pin(p)


def receipt(o,text,brain):
    extra = {'prompt','tokens','length'} if brain else set()
    need(set(o)=={'packet','logits','head','margin','compute_ns','commands'}|extra and valid(o['packet']) and
         type(o['compute_ns']) is int and 0<o['compute_ns']<LIMIT,'incorrect response fields')
    index,margin = policy.choice(o['logits'])
    target = policy.TARGETS.index(text.removeprefix('slide only the ').split(' without lifting it ',1)[0])
    h = 4*target+index
    need(type(o['head']) is int and o['head']==h and type(o['margin']) is float and o['margin']==margin and
         o['commands']==fit()['heads'][h],'incorrect motor selection')
    if brain:
        need(o['prompt']==sha(policy.CUE.format(text).encode()) and valid(o['tokens']) and
             type(o['length']) is int and o['length']>0,'prompt drift')
    return {k:v for k,v in o.items() if k!='compute_ns'}


def recount(o,i,j,side):
    job = task.generate(i,j)[0]
    start = source()[i]['screens'][j]['start']
    need(set(o)=={'key','front','reads','brain','skill','owner','z','clock','motion','replay','replay_ns'} and
         o['key']==key(i,j,side) and o['front']==front(i) and type(o['reads']) is int and o['reads']==1,
         'wrong request, frame or read count')
    brain,skill = [receipt(o[r],job['instruction'],r=='brain') for r in ('brain','skill')]
    need(brain['packet']==skill['packet'],'different packets')
    duration = o['clock']
    need(len(duration)==5 and all(type(n) is int and n>0 for n in duration),'invalid clock')
    wall,acq,a,b,dispatch = duration
    need(wall==acq+a+b+dispatch and wall<LIMIT and a>=o['brain']['compute_ns'] and b>=o['skill']['compute_ns'],
         'uncharged cost or deadline')
    back,why = authority(side,brain['margin'],o['z'])
    need(o['owner']=='S'*back+'B'*(N-back),'wrong control provenance')
    expected,first = brain['commands'],None
    if back and brain['head']!=skill['head']:
        cell = mixtures()[f"{brain['head']}:{skill['head']}"]
        expected,first = cell['hashes'][back-223],cell['first']
    m = o['motion']
    need(set(m)=={'start','key','states','raw','signals','commands','sim_us'} and m['start']==pin(start) and
         m['commands']==expected and m['key']==o['key'] and m['sim_us']==14000000 and valid(m['states']) and
         valid(m['raw']) and pin(m)==o['replay'] and type(o['replay_ns']) is int and 0<o['replay_ns']<LIMIT,
         'unverified, changed or misrouted trajectory')
    own,swapped = [task.score(m['signals'],start['gap_um'],r) for r in (j,1-j)]
    truth = label(i,j)
    return dict(index=i,role=j,side=side,target=job['semantic'][0],truth=truth,brain=brain['head'],skill=skill['head'],
                margin=brain['margin'],requested=brain['margin']<2,selected=skill['head'] if back else brain['head'],
                delegated_ticks=back,reason=why,contact_at_return=bool(m['signals'][back-1][12]) if back else None,
                first_change=first,swapped=swapped['strict'],**own)


def both(records,i,j):
    pair = {side:o for side,o in zip(MODES if (i+j)%2==0 else MODES[::-1],records,strict=True)}
    a,b = [pair[mode] for mode in MODES]
    rows = [recount(pair[mode],i,j,mode) for mode in MODES]
    for r in ('brain','skill'):
        need(enc(dict(a[r],compute_ns=0))==enc(dict(b[r],compute_ns=0)),'changed proposals')
    first = rows[1]['first_change']
    upto = N if first is None else first
    need(a['z'][:upto+1]==b['z'][:upto+1] and a['motion']['signals'][:upto]==b['motion']['signals'][:upto],
         'physical prefix divergence')
    if first is None:
        need(enc(dict(a['motion'],key=''))==enc(dict(b['motion'],key='')),'same commands, different outcome')
    else:
        need(a['motion']['commands']!=b['motion']['commands'],'false command change')
    return rows


def summary(records,ids):
    need(len(records)==4*len(ids) and tuple(ids)==tuple(sorted(set(ids))) and set(ids)<=set(TEST),'bad denominator')
    pairs = [both(records[k*4+j*2:k*4+j*2+2],i,j) for k,i in enumerate(ids) for j in (0,1)]
    sides = {}
    for idx,mode in enumerate(MODES):
        rows = [pair[idx] for pair in pairs]
        sides[mode] = dict(n=len(rows),**{s:sum(int(r[s]) for r in rows) for s in
                           ('strict','low_impact','swapped','relation20','released20','safe','other_first','lost_at_end')},
                           both=sum(rows[k]['strict'] and rows[k+1]['strict'] for k in range(0,len(rows),2)),
                           matched=sum(r['selected']==r['truth'] for r in rows),
                           touched=sum(r['first_target'] is not None for r in rows),
                           protected=sum(r['first_other'] is not None for r in rows))
    hy = [h for d,h in pairs]
    flips = {k:0 for k in ('rescue','harm','stay_pass','stay_fail')}
    for d,h in pairs:
        flips[('stay_pass' if h['strict'] else 'harm') if d['strict'] else ('rescue' if h['strict'] else 'stay_fail')]+=1
    return dict(seal=pin(records),starts=len(ids),sides=sides,flips=flips,
                skill_match=sum(r['skill']==r['truth'] for r in hy),grants=sum(r['requested'] for r in hy),
                rise=sum(r['reason']=='rise' for r in hy),cap=sum(r['reason']=='cap' for r in hy),
                changes=sum(r['first_change'] is not None for r in hy),replays=len(records)),pairs


def verify(phase):
    need(phase in PHASES,'unknown phase')
    artifact = read(HERE/(phase+'.json.gz'))
    need(set(artifact)=={'records','plan','phase','summary'} and artifact['plan']==lock() and
         artifact['phase']==phase,'wrong evidence version')
    result,_ = summary(artifact['records'],PHASES[phase])
    need(enc(result)==enc(artifact['summary']),'different totals')
    return artifact['records']


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--freeze',type=Path)
    parser.add_argument('--pilot',action='store_true')
    parser.add_argument('--verify')
    opt = parser.parse_args()
    if opt.freeze:
        packed(HERE/'splices.json.gz',mix(fit_data(opt.freeze.resolve())[1]))
        save(HERE/'plan.json',plan())
        print(lock())
    else:
        data = verify('pilot')+([] if opt.pilot else verify('tail'))
        result,_ = summary(data,PHASES['pilot'] if opt.pilot else TEST)
        need(not opt.verify or result['seal']==opt.verify,'wrong external seal')
        print(enc(result).decode())
