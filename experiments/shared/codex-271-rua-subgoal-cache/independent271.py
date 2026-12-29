"""Recount published bit streams with sets of one-based ticks, no benchmark imports."""
from collections import Counter
import gzip
from hashlib import sha256
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
BASE = HERE.parent
FIRST = 'f7b568caeaf8d42fb160ef777912e8a756718383eae417672d228fcd5e1c7c60'
SOURCES = ['b04cd380875bca87d5c8704604db6c5b3d73b0225d82c2845e52c17d4e1c186d',
           '8307590a31c9940ee3f8d77e333fe6e22e2a7c29f40b2cad797a3528b8b788cd',
           '92ce3e587e4730fb51d6850a4a2d3739bd40c64734d4663986a579bb9a4bf2cd',
           'b35b94d7961a7dde6d8da8a23bef9d9589ac0ef1afe9e7cae176c33357292181',
           '189683f308b5b5b3339389b5eb0487ef26b2a688edde3e3e391514159c50981d',
           '22b88b334aada7624bcd8e30b95661db0479dcd5d4703d222502cc23967eca83']


def need(x):
    if not x:
        raise ValueError('different or incomplete evidence')


def pin(x):
    return sha256(json.dumps(x,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()


def load(path,expected=None):
    raw = path.read_bytes()
    if path.suffix=='.gz':
        raw = gzip.decompress(raw)
    data = json.loads(raw)
    need(expected is None or pin(data)==expected)
    return data


def frames(seq):
    need(len(seq)==560 and set(seq)<=set('01234567'))
    truth,support,touch = [{i for i,v in enumerate(seq,1) if int(v)&flag} for flag in (1,2,4)]
    return (truth & support)-touch, touch


def recount(inputs):
    n = len(inputs)
    scores = dict.fromkeys(('synchronized','opportunities','uninterrupted','recovered','lost','late_first',
                            'invalidated_without_finger','lost_without_finger'),0)
    tables = {k:dict(tp=0,fp=0,tn=0,fn=0) for k in ('remember_return','latch_any_window','refresh_if_touched')}
    causes,times = Counter(),Counter()
    final = set(range(551,561))
    tail = set(range(281,561))
    def has_window(ts,lo):
        return any(set(range(i,i+10))<=ts for i in range(lo,lo+271))
    for first,second in inputs:
        a,touch = frames(first)
        b,_ = frames(second)
        start = set(range(271,281))<=a
        target = final<=a and final<=b
        scores['synchronized'] += target
        scores['opportunities'] += start
        scores['late_first'] += not start and final<=a
        if start:
            gone = tail-a
            if gone:
                t = min(gone)
                code = int(first[t-1])
                causes['+'.join(k for k,v in [('predicate',not code&1),('direct_contact',not code&2),
                                               ('release',code&4)] if v)] += 1
                times[str(t-280)] += 1
                scores['invalidated_without_finger'] += not (tail & touch)
                scores['lost_without_finger'] += not (tail & touch) and not final<=a
            scores['uninterrupted' if not gone else 'recovered' if final<=a else 'lost'] += 1
        cached = start and final<=b
        guesses = dict(remember_return=cached,latch_any_window=has_window(a,1) and has_window(b,281),
                       refresh_if_touched=target if tail&touch else cached)
        for k,v in guesses.items():
            tables[k][('tn','fp','fn','tp')[2*target+v]] += 1
    for table in tables.values():
        accepted = table['tp']+table['fp']
        table.update(accepted=accepted,false_share=table['fp']/accepted if accepted else None)
    opp = scores['opportunities']
    return dict(scores,n=n,rules=tables,first_bad_offsets=dict(times),missing_conditions=dict(causes),
                invalidation_share=sum(times.values())/opp if opp else None)


def trained():
    path = BASE/'codex-194-rua-ordered-learned-skills'
    files = ['plan.json','pilot.json',*(f'shard{i}.json.gz' for i in range(4))]
    plan,*batches = [load(path/k,d) for k,d in zip(files,SOURCES,strict=True)]
    history = {r['ticket']['slot']:r for group in batches for r in group}
    need(set(history)==set(range(22)) and sum(map(len,batches))==22)
    groups = dict(sentence=[],reverse=[],all=[])
    for i,r in sorted(history.items()):
        ref = plan['arms'][i]
        need(r['ticket']==dict(slot=i,key=ref['key'],roster=SOURCES[0]) and ref['case']==i//2)
        task = plan['cases'][ref['case']]
        q = r['wire']['queries']
        need(r['wire']['ticks']==560 and r['wire']['returned']==len(q) and
             [b['frame'] for a,b in zip(q,q[1:]) if a['prompt']!=b['prompt']]==[280])
        pair = [r['physical']['dual']['atoms'][k['goal']] for k in task['components']]
        if ref['reverse']:
            pair.reverse()
        groups['reverse' if ref['reverse'] else 'sentence'].append(pair)
        groups['all'].append(pair)
    return {k:recount(v) for k,v in groups.items()}


def geometry(folder,plan,source):
    path = BASE/folder
    jobs = load(path/'plan.json.gz',plan)['jobs']
    rows = load(path/'pilot.json')+load(path/'rest.json.gz')
    need(len(jobs)==len(rows)==350 and pin(rows)==source)
    inputs = []
    for i,(j,x) in enumerate(zip(jobs,rows,strict=True)):
        need(x['ticket']==dict(index=i,roster=plan,key=j['key']) and x['replay']==pin(x['physical']))
        logs = x['physical']['streams']
        inputs.append([''.join(str(int(a)|(4 if int(b) else 0)) for a,b in zip(
                         logs['atoms'][goal],logs['fingers'][obj+'_1'],strict=True))
                       for goal,obj in zip(j['goal'].split('-'),j['scene'].split('--')[2:],strict=True)])
    return recount(inputs)


def verify():
    expected = load(HERE/'first.json',FIRST)
    need(pin(trained())==pin(expected['ordered']['result']['by_order']))
    split = geometry('codex-267-atlas-tabletop-witness',
                    '3604bb6ae9c1124549ecc1cb07d41324017d12d3458f496c7764d286fc285c0c',expected['split']['source'])
    need(pin(split)==pin(expected['split']['result']))
    return FIRST


if __name__=='__main__':
    print(verify())
