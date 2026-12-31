"""Conditional action envelope: never infer an unissued physical grant from a confidence score."""
import argparse
import csv
import io
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE),str(HERE.parent/'codex-369-rua-alignment-authority')]
import read369 as a
from read369 import enc,fit,need,pin,read,save,source,task,valid

PROTOCOL = 'one-look-unobserved-grants-v1'
PARENT = 'bbaa61def66430c7a6f408868bc6b02f52445ee95f95cee9f8784ba878df1c17'
LABELS = ('direct','hybrid','always_grant')


def kind(issued,different):
    need(type(issued) is bool and type(different) is bool,'unknown branch')
    return 'observed' if issued else ('missing' if different else 'identical')


def interval(bits):
    need(all(v is None or type(v) is bool for v in bits),'ambiguous result')
    return [bits.count(True),len(bits)-bits.count(False)]


def bounds(states):
    """Observed no-grant strict status and true/false/unknown for forced grant."""
    need(all(type(d) is bool and (s is None or type(s) is bool) for d,s in states),'wrong state')
    return dict(n=len(states),direct=sum(d for d,s in states),always_grant=interval([s for d,s in states]),
                best=interval([d or s for d,s in states]),rescue=interval([s for d,s in states if not d]),
                harm=interval([None if s is None else not s for d,s in states if d]))


def identify(records):
    need(a.lock()==PARENT,'wrong parent')
    _,rows = a.summary(records,a.TEST)
    by_id = {o['key']:o for o in records}
    observed = {i:set() for i in a.TEST}
    pairs = []
    for left,right in rows:
        i,j = left['index'],left['role']
        d,h = [by_id[a.key(i,j,side)] for side in a.MODES]
        observed[i].update(t['motion']['commands'] for t in (d,h))
        mode = kind(right['delegated_ticks']>0,d['brain']['commands']!=d['skill']['commands'])
        pairs.append((i,j,d,h,mode,left['strict'],None if mode=='missing' else right['strict']))
    parent = pin(records)
    plan = dict(protocol=PROTOCOL,parent=parent,prior_plan=PARENT,
                sources={k:a.file_sha(HERE/k) for k in ('read371.py','run371.py')},
                before=bounds([(x,y) for *_,x,y in pairs]),cells=[])
    keys = set(by_id)
    for i,j,d,h,mode,x,y in pairs:
        key = None
        if mode=='missing':
            spec = a.mixtures()[str(d['brain']['head'])+':'+str(d['skill']['head'])]
            forbidden = observed[i] | {r['motion']['commands'] for r in source()[i]['arms']}
            need(not forbidden.intersection(spec['hashes']),'overlap with existing commands at this start')
            observed[i].update(spec['hashes'])
            key = pin([PROTOCOL,parent,d['key'],h['key'],spec])
            need(key not in keys,'existing grant')
            keys.add(key)
        plan['cells'].append(dict(index=i,role=j,source=mode,direct=d['key'],hybrid=h['key'],key=key))
    return plan,by_id


def prepare():
    return identify(a.verify('pilot')+a.verify('tail'))


def lock():
    plan,by_id = prepare()
    need(enc(plan)==enc(read(HERE/'plan.json')),'changed plan')
    return plan,by_id


def missing(plan):
    return [s for s in plan['cells'] if s['source']=='missing']


def issue(plan):
    return dict(plan=pin(plan),keys=[r['key'] for r in missing(plan)])


def verify_forced(row,cell,d):
    i,j = cell['index'],cell['role']
    need(cell['source']=='missing' and set(row)=={'key','z','owner','motion','wall','replay','replay_ns','height_replay'}
         and valid(row['key']) and row['key']==cell['key'],'wrong grant receipt')
    t,reason = a.authority('hybrid',0.,row['z'])
    need(223<=t<=255 and row['owner']=='S'*t+'B'*(280-t) and row['height_replay']==pin(row['z']),
         'incorrect return or changed proprioception')
    m = row['motion']
    record = a.mixtures()[str(d['brain']['head'])+':'+str(d['skill']['head'])]
    need(m.keys()==d['motion'].keys() and m['key']==cell['key'] and m['start']==d['motion']['start'] and
         m['commands']==record['hashes'][t-223] and m['sim_us']==14000000 and valid(m['states']) and
         valid(m['raw']) and pin(m)==row['replay'] and
         all(type(row[k]) is int and 0<row[k]<a.LIMIT for k in ('wall','replay_ns')),'wrong splice or replay')
    k = record['first']
    need(row['z'][:k+1]==d['z'][:k+1] and m['signals'][:k]==d['motion']['signals'][:k],'pre-change drift')
    task.score(m['signals'],source()[i]['screens'][0]['start']['gap_um'],j)
    return t,reason


def bucket(strict,touched,error):
    if strict:
        return 'strict'
    if not touched:
        return 'no_target_contact'
    if error < -20000:
        return 'short'
    if error > 20000:
        return 'overshoot'
    return 'other_gate'


def evaluate(i,j,head,signals,back):
    gap = source()[i]['screens'][0]['start']['gap_um']
    verdict = task.score(signals,gap,j)
    goal = gap if j==0 else -gap
    sign = 1 if goal>0 else -1
    at_return = sign*(signals[back-1][4*j]-goal) if back else None
    final = sign*verdict['final_target_error_um']
    touched = verdict['first_target'] is not None
    strict = verdict['strict']
    return dict(match=head==a.label(i,j),strict=strict,low_impact=verdict['low_impact'],touched=touched,
                end_error_um=final,return_tick=back,return_error_um=at_return,
                at_depth_on_return=abs(at_return)<=20000 if back else None,
                bucket=bucket(strict,touched,final))


def totals(obs):
    matched = [r for r in obs if r['match']]
    returns = [r for r in matched if r['return_tick']]
    return dict(n=len(obs),strict=sum(r['strict'] for r in obs),low_impact=sum(r['low_impact'] for r in obs),
                both=sum(x['strict'] and y['strict'] for x,y in zip(obs[::2],obs[1::2],strict=True)),
                matched=len(matched),touched=sum(r['touched'] for r in matched),
                matched_buckets={k:sum(o['bucket']==k for o in matched) for k in
                                 ('no_target_contact','short','overshoot','other_gate','strict')},
                measured_returns_on_match=len(returns),on_depth_when_returned=sum(r['at_depth_on_return'] for r in returns),
                beyond_band_still_beyond=sum(r['return_error_um']>20000 and r['end_error_um']>20000 for r in returns),
                short_still_short=sum(r['return_error_um']< -20000 and r['end_error_um']< -20000 for r in returns))


def report(plan,by_id,forced):
    need([r['key'] for r in forced]==issue(plan)['keys'],'wrong supplemental denominator or order')
    extra = iter(forced)
    rows,table = [],[]
    for cell in plan['cells']:
        i,j,status = cell['index'],cell['role'],cell['source']
        d,h = (by_id[cell[k]] for k in ('direct','hybrid'))
        brain,skill = d['brain']['head'],d['skill']['head']
        back = h['owner'].count('S') or None
        if status=='missing':
            branch = next(extra)
            t,_ = verify_forced(branch,cell,d)
        else:
            branch,t = h,back
        direct = evaluate(i,j,brain,d['motion']['signals'],None)
        hybrid = evaluate(i,j,skill if back else brain,h['motion']['signals'],back)
        grant = evaluate(i,j,skill,branch['motion']['signals'],t)
        decision = dict(index=i,role=j,grant_source='new_control' if status=='missing' else status,
                        target=task.generate(i,j)[0]['semantic'][0],eligible_direct=d['key'],
                        measured_grant=branch['key'] if t else None,
                        direct=direct,hybrid=hybrid,always_grant=grant)
        rows.append(decision)
        table.append({**{k:v for k,v in decision.items() if k not in LABELS},
                      **{s+'_'+k:v for s in LABELS for k,v in decision[s].items()}})
    pairs = [(r['direct']['strict'],r['always_grant']['strict']) for r in rows]
    chosen = [r['hybrid']['strict'] for r in rows]
    summary = dict(plan=pin(plan),supplement=pin(forced),table=pin(table),before=plan['before'],after=bounds(pairs),
                   branches={s:sum(r['grant_source']==s for r in rows) for s in ('observed','identical','new_control')},
                   never_success=sum(not (d or s) for d,s in pairs),
                   missed_success=sum((d or s) and not h for (d,s),h in zip(pairs,chosen,strict=True)),
                   modes={k:totals([r[k] for r in rows]) for k in LABELS})
    for name in ('best','always_grant','harm','rescue'):
        lower,upper = plan['before'][name]
        result,end = summary['after'][name]
        need(lower<=result==end<=upper,'outside identification interval')
    text = io.StringIO()
    writer = csv.DictWriter(text,fieldnames=list(table[0]),lineterminator='\n')
    writer.writeheader()
    writer.writerows(table)
    return summary,text.getvalue().encode('ascii')


def verify():
    plan,by_id = lock()
    summary,data = report(plan,by_id,read(HERE/'forced.json.gz'))
    need(enc(summary)==enc(read(HERE/'summary.json')) and
         data==(HERE/'requests.csv').read_bytes().replace(b'\r\n',b'\n'),'changed summary or table')
    return summary


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    branch = p.add_mutually_exclusive_group()
    branch.add_argument('--freeze',action='store_true')
    branch.add_argument('--permit',action='store_true')
    branch.add_argument('--verify')
    opt = p.parse_args()
    if opt.freeze:
        plan,_ = prepare()
        save(HERE/'plan.json',plan)
        print('plan',pin(plan),plan['before'],len(missing(plan)))
    elif opt.permit:
        plan,_ = lock()
        grant = issue(plan)
        save(HERE/'release.json',grant)
        print('permit',pin(grant),len(grant['keys']))
    else:
        summary = verify()
        need(not opt.verify or pin(summary)==opt.verify,'mismatched independent seal')
        print(pin(summary),enc(summary).decode())
