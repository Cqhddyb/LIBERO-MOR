"""Do selection and independent judge validation need different populations?"""
import argparse
from collections import Counter
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
PAIRED = HERE.parent/'codex-271-rua-subgoal-cache'
SQUARE = HERE.parent/'codex-270-atlas-destination-square'
sys.path[:0] = [str(HERE),str(HERE.parents[2]/'scripts'),str(PAIRED),str(SQUARE)]
import controls273
import example_host
import independent270 as parent
import independent271 as previous
import vla_diag_rua_pair_judge as judge
import vla_diag_rua_subgoal_cache as cache
from vla_diag_rua_pair_judge import need, pin, encode, read

CARD = '1a7f56a702f1994aaba843c6efbba6ea4cc0d77b5597707a8521a6e94fcb6f75'
SHARED = '392c3b912dcaa1bc4ffcbfb04ca22496650009edd931b04f7ba25c83734a116d'
RULES = dict(last_tick='strict',one_target='strict',ignore_fingers='strict',use_local='strict',
             copy_strict='tolerant',ignore_motion='tolerant',sum_contacts='tolerant',
             remember_return='synchronized',latch_any_window='synchronized',refresh_if_touched='synchronized')


def project(job,row):
    s = row['physical']['streams']
    objects = [*job['scene'].split('--')[2:],'wooden_tray','basket','white_yellow_mug']
    names = dict(zip('abprx',(k+'_1' for k in objects),strict=True))
    fingers = {k:s['fingers'][n] for k,n in names.items()}
    col = s['collateral']
    others = {k:{f:col['by_body'][n][f] for f in ('max_deg','max_mm','contact_ticks')}
              for k,n in names.items() if n in col['by_body']}
    return dict(goal=job['goal'],ticks=560,measurement=dict(atoms=s['atoms'],fingers=fingers,
                                                         others=others,other_union=col['contact_ticks']))


def trace(row):
    m = row['measurement']
    return cache.trace(*[''.join(str(int(a)+4*(b!='0')) for a,b in zip(
        m['atoms'][k],m['fingers'][k[0]],strict=True)) for k in row['goal'].split('-')])


def history():
    card = parent.load(SQUARE/'card.json',CARD)
    need(pin(card['core'])==pin(parent.recount(True)),'changed parent')
    kept = set(card['core']['square_slots'])
    a,b,c,d = parent.inputs(True)
    split = previous.load(PAIRED/'first.json',previous.FIRST)['split']
    shared = previous.load(PAIRED/'shared.json',SHARED)['shared']
    cases,selected = [],[]
    for jobs,rows,count,expected in [(c,d,parent.split.count,split),(a,b,parent.count,shared)]:
        need(pin(rows)==expected['source'],'changed physical source')
        panel = []
        for i,(job,row) in enumerate(zip(jobs,rows,strict=True)):
            orig = count(i,job,row)
            item = project(job,row)
            result = judge.evaluate(item)
            check = trace(item)
            need(all(result[k] is orig[k] for k in ('strict','tolerant')) and
                 result['synchronized'] is check['synchronized'],'parent disagreement')
            cases.append(item)
            selected.append(job['slot'] in kept)
            panel.append(check)
        need(pin(cache.summarize(panel))==pin(expected['result']),'not the same segment outcomes')
    need(len(cases)==700 and sum(selected)==604,'changed selection')
    return cases,selected


def shortcuts(row,ref):
    m = row['measurement']
    fingers = m['fingers']
    goals = [m['atoms'][k] for k in row['goal'].split('-')]
    ends = [all(x in '13' for x in s[-10:]) for s in goals]
    clear = all(s.endswith('0'*10) for s in fingers.values())
    free = all(fingers[k].endswith('0'*10) for k in 'ab')
    small = all(max(v['max_mm'],v['max_deg'])<=10+1e-9 for v in m['others'].values())
    total = sum(v['contact_ticks'] for v in m['others'].values())
    cached = trace(row)
    return dict(last_tick=all(s[-1] in '13' for s in goals) and all(s[-1]=='0' for s in fingers.values()),
                one_target=any(ends) and clear,ignore_fingers=all(ends),use_local=ref['synchronized'],
                copy_strict=ref['strict'],ignore_motion=all(ends) and free and m['other_union']<=2,
                sum_contacts=all(ends) and free and small and total<=2,
                **{k:cached[k] for k in cache.METHODS})


def differences(rows):
    stats = {key:dict(field=field,fp=0,fn=0,n=0) for key,field in RULES.items()}
    positives = Counter(dict.fromkeys(judge.COLUMNS,0))
    truncated = mislabeled = 0
    for row in rows:
        ref = judge.evaluate(row)
        if ref['strict'] is None:
            need(all(v is None for v in ref.values()),'partial verdict')
            truncated += 1
            mislabeled += dict.fromkeys(judge.COLUMNS,False)!=ref
            continue
        positives.update(ref)
        broken = shortcuts(row,ref)
        need(set(broken)==set(RULES),'wrong rules')
        for key,target in RULES.items():
            stats[key]['n'] += 1
            if broken[key]!=ref[target]:
                stats[key]['fp' if broken[key] else 'fn'] += 1
    return dict(cases=len(rows),complete=len(rows)-truncated,positives=dict(positives),errors=stats,
                undetected=sorted(k for k,v in stats.items() if v['n'] and not (v['fp'] or v['fn'])),
                truncated_as_failure=dict(n=truncated,disagreements=mislabeled if truncated else None))


def build():
    real,mask = history()
    synthetic = controls273.cases()
    panels = {'all':differences(real),'selected':differences([v for v,k in zip(real,mask,strict=True) if k]),
              'excluded':differences([v for v,k in zip(real,mask,strict=True) if not k]),
              'synthetic':differences(synthetic)}
    for key in RULES:
        for metric in ('n','fp','fn'):
            need(panels['all']['errors'][key][metric]==sum(panels[k]['errors'][key][metric]
                 for k in ('selected','excluded')),'unmatched partitions')
    batches = dict(controls=judge.challenge(real),boundaries=judge.challenge(synthetic))
    for batch in batches.values():
        need(judge.compare(batch,pin(batch),example_host.reply(batch))['ok'],'host mismatch')
    doc = dict(schema='rua-pair-judge-control-v1',source=CARD,cache_panel=SHARED,
               challenges={k:pin(v) for k,v in batches.items()},panels=panels,
               hidden_by_selection=sorted(set(panels['selected']['undetected'])-set(panels['all']['undetected'])),
               new_trials=0,policy_score=None)
    return doc,batches


def checked():
    doc,batches = build()
    need(pin(doc)==pin(read(HERE/'card.json')),'different evidence')
    return doc,batches


def display():
    doc,_ = checked()
    for name,p in doc['panels'].items():
        print('Two-target judge |',name,p['cases'],'undetected on complete rows:',p['undetected'])


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--write',action='store_true')
    args = parser.parse_args()
    result,_ = build()
    if args.write:
        with (HERE/'card.json').open('xb') as file:
            file.write(encode(result)+b'\n')
    need(pin(result)==pin(read(HERE/'card.json')),'changed summary')
    print(pin(result),result['challenges'])
    for k,v in result['panels'].items():
        print(k,v['positives'],v['undetected'])
    for name in RULES:
        print(name,[(p['errors'][name]['fp'],p['errors'][name]['fn']) for p in result['panels'].values()])
