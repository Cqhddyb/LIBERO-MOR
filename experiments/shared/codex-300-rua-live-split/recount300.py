"""Second reader: raw two-logit replies, return points and post-step streams. No host imports."""
from collections import Counter, defaultdict
import gzip
from hashlib import sha256
import json
import math
from pathlib import Path
from statistics import median
import sys

HERE = Path(__file__).resolve().parent
GOALS = ('ap-br','ar-bp')
METRICS = ('strict','witnessed','low_impact')
CONTROLS = {'dev': ('pilot','e85059830bc277602f773d459cfca5f0773b2a3d04431f9fdfa152dc3d2a420e'),
            'transfer': ('rest','79497a11ee1718eb2f092a479a28563d814dded44ae77a40585a2182d98abdd5')}


def check(condition, message):
    if not condition:
        raise ValueError(message)


def pin(x):
    return sha256(json.dumps(x, sort_keys=True, allow_nan=False, separators=(',',':')).encode()).hexdigest()


def inputs(part):
    def read(folder,name):
        return json.loads(gzip.decompress((folder/(name+'.json.gz')).read_bytes()))
    name,digest = CONTROLS[part]
    ctrl = read(HERE.parent/'codex-293-rua-split-repair',name)
    check(pin(ctrl)==digest,'different counterfactual records')
    return read(HERE,part),read(HERE,part+'-peer'),ctrl


def physical(row,goal):
    t,d = row['ticket'],row['physical']
    streams = d['streams']
    atoms,fingers = streams['atoms'],streams['fingers']
    a,b = goal.split('-')
    first,second = [name+'_1' for name in t['scene'].split('--')[2:]]
    free = [not any(int(c) for c in tick) for tick in zip(*fingers.values(), strict=True)]
    check(len(free)==840 and all(len(s)==840 for s in atoms.values()),'missing ticks')
    def placed(key,end):
        return all(int(c)&1 for c in atoms[key][end-10:end])
    def stable(key,end):
        return placed(key,end) and all(free[end-10:end])
    present = {k for k in ('ap','ar') if stable(k,280)}
    begin = 'ready' if present=={a} else 'wrong_bin' if len(present)==1 else 'ambiguous' if present else 'unconfirmed'
    run,ever = 0,None
    for i,clear in enumerate(free):
        run = run+1 if clear and int(atoms[a][i]) & int(atoms[b][i]) & 1 else 0
        if run==10 and ever is None:
            ever = i+1
    end = run>=10
    moved = all(d['events'][i][2] is not None for i in ((0,2) if t['arm'] in ('keep','reroute_b') else (0,1,2)))
    direct = all(atoms[k][-10:]=='3'*10 for k in (a,b))
    clean = all(not (int(c)&1) for k in set(atoms)-{a,b} for c in atoms[k][-10:])
    other, = streams['collateral']['by_body'].values()
    minor = other['max_mm']<=10+1e-9 and other['max_deg']<=10+1e-9 and other['contact_ticks']<=2
    released = all(fingers[name][-10:]=='0'*10 for name in (first,second))
    return dict(start=begin,strict=end,witnessed=end and direct and moved and clean,
                low_impact=placed(a,840) and placed(b,840) and released and minor,first_strict=ever,
                a_lost=stable(a,560) and not stable(a,840),lost=None if ever is None else not end,
                touched=other['contact_ticks']>0,light_touch=minor and other['contact_ticks']>0)


def reply(call):
    negative,positive = call['logits']
    check(all(type(v) is float and math.isfinite(v) for v in (negative,positive)),'bad logits')
    choice = 'INVALID' if negative==positive else 'true' if positive>negative else 'false'
    check(choice==call['answer'] and call['local_ns']>0,'different decoding')
    return call['question'],call['packet'],choice


def recount(part,rows,peer,ctrl):
    offset,n = (0,16) if part=='dev' else (16,584)
    check(len(rows)==n and len(ctrl)==2*n and [r['index'] for r in rows]==list(range(offset,offset+n)), 'denominator')
    signals = Counter(map(reply,peer['calls']))
    verbs = Counter()
    timings = defaultdict(list)
    totals,model = Counter(),Counter()
    strata = defaultdict(Counter)
    keys = {}
    for i,row in enumerate(rows):
        reg,doc = row['registration'],row['receipt']
        goal,start = GOALS[i%2],GOALS[i//2%2]
        check((reg['goal'],reg['initial'])==(goal,start),'reordered instruction or prefix')
        subset = ctrl[4*(i//2):4*(i//2)+4]
        table = {r['ticket']['arm']:r for r in subset}
        check(set(table)=={'keep','reroute_b','regrasp_a','both'} and
              all(r['ticket']['branch']==start for r in subset),'missing arm')
        decisions,returns = doc['decisions'],doc['returns']
        check(len(decisions)==min(len(returns),2) and 1<=len(returns)<=3,'grant count')
        replay = row['replay']
        check(replay['images']==[d['packet'] for d in decisions] and replay['physical']==row['physical'] and
              replay['ticks']==280*len(returns) and doc['simulated_us']==50000*replay['ticks'],'replay drift')
        for j,r in enumerate(returns):
            check(r['end']['tick']==280*(j+1) and r['confirmed']==280 and r['end']['owner']=='supervisor' and
                  r['end']['session']==reg['session'] and r['end']['sim_us']==14000000*(j+1),'return boundary')
            if j>=2:
                continue
            q = decisions[j]
            check(q['tick']==r['end']['tick'] and q['grant']==r['grant'] and q['boundary']==pin(r['end']) and
                  q['field']==('retry_first','second_to_basket')[j],'stale decision')
            verbs[q['question'],q['packet'],q['value']] += 1
        model['ticks'] += replay['ticks']
        model['grants'] += len(returns)
        model['decisions'] += len(decisions)
        times = dict(sim=1000*doc['simulated_us'],control_wall=doc['wall_ns'],judge=doc['judge_ns'],
                     reset=row['reset_ns'],total_including_reset_judge=row['elapsed_ns'])
        times['control_minus_sim'] = times['control_wall']-times['sim']
        for k in ('camera_ns','wait_ns','ready_ns'):
            times[k] = sum(d[k] for d in decisions)
        for k,v in times.items():
            timings[k].append(v)
        first = decisions[0]['value']
        last = decisions[1]['value'] if len(decisions)==2 else None
        valid = len(returns)==3
        check(valid==(last in ('false','true')) and (first=='INVALID')==(len(returns)==1),'invalid continuation')
        retry = first=='true'
        second_ok = valid and (last=='true')==(goal[-1]=='r')
        panel = {k:physical(r,goal) for k,r in table.items()}
        state = panel['keep']['start']
        check(all(m['start']==state for m in panel.values()),'mismatched hand-back')
        first_ok = state=='ready' and first=='false' or state=='wrong_bin' and retry
        bits = dict(n=True,hold=first=='false',retry=retry,missed_wrong=state=='wrong_bin' and first=='false',
                    retried_ready=state=='ready' and retry,first_ok=first_ok,second_ok=second_ok,
                    command_ok=first_ok and second_ok,first_resolved=state in ('ready','wrong_bin'))
        if valid:
            same = (last=='true')==(start[-1]=='r')
            arm = (('keep','reroute_b'),('regrasp_a','both'))[int(retry)][int(not same)]
            picked = table[arm]
            check(arm==doc['arm'] and row['physical']==picked['replay']==pin(picked['physical']) and
                  picked['physical']['ends']==[r['end']['state'] for r in returns], 'different executed path')
            live = panel[arm]
            check(all(doc['outcome'][k]==v for k,v in live.items()),'judge drift')
        else:
            check(doc['arm'] is doc['outcome'] is None, 'partial success')
            live = {}
        for k in ('lost','a_lost','touched','light_touch'):
            bits[k] = bool(live.get(k))
        bits['ever'] = live.get('first_strict') is not None
        for metric in METRICS:
            hit = bool(live.get(metric))
            kept = panel['keep'][metric]
            right = ('keep','regrasp_a') if start==goal else ('reroute_b','both')
            opportunity = state=='wrong_bin' and not panel[right[0]][metric] and panel[right[1]][metric]
            bits[metric] = hit
            bits['correct_'+metric] = first_ok and second_ok and hit
            bits['initial_'+metric] = kept
            bits['gain_'+metric] = hit and not kept
            bits['loss_'+metric] = kept and not hit
            bits['possible_'+metric] = any(r[metric] for r in panel.values())
            bits['rescuable_'+metric] = opportunity
            bits['declined_'+metric] = opportunity and first=='false'
            bits['rescued_'+metric] = opportunity and retry and second_ok and hit
        totals.update(bits)
        strata[state].update(bits)
        keys[i//4,goal,start] = bits
    check(signals==verbs,'different peer and host decisions')
    timings['worker_per_call'] = [c['local_ns'] for c in peer['calls']]
    clocks = {k:dict(n=len(v),total=sum(v),median=median(v),p95=sorted(v)[math.ceil(.95*len(v))-1])
              for k,v in timings.items()}
    coverage = {}
    for k in ('first_ok','second_ok','command_ok',*METRICS,'correct_witnessed','possible_witnessed'):
        groups = range(n//4)
        both = sum(all(keys[i,g,b][k] for b in GOALS) for i in groups for g in GOALS)
        flip = sum(all(keys[i,g,b][k] for g in GOALS) for i in groups for b in GOALS)
        all4 = sum(all(keys[i,g,b][k] for g in GOALS for b in GOALS) for i in groups)
        coverage[k] = dict(same_instruction_both_starts=both,same_prefix_both_instructions=flip,all_four=all4)
    return dict(physical=dict(model,digest=pin(rows),rows=n),total=dict(totals),by_state=dict(strata),
                peer=pin(peer),timing=clocks,paired=coverage)


def compare(independent,reported):
    def subset(m,n):
        for k,v in m.items():
            check(k in n,'missing field '+k)
            if isinstance(v,dict):
                subset(v,n[k])
            else:
                check(v==n[k],'disagree: '+k)
    subset(independent,reported)


if __name__=='__main__':
    phase, = sys.argv[1:]
    result = recount(phase,*inputs(phase))
    # The scorer is consulted only after the independent reconstruction is complete.
    sys.path.insert(0,str(HERE))
    from score300 import report
    card = report(phase)
    compare(result,card)
    print(phase, 'matched',pin(result), 'score',pin(card))
