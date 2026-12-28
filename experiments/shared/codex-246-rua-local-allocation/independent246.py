"""Recount quotas directly from issued questions, answers and original source identities."""
from collections import Counter,defaultdict
from hashlib import sha256
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'codex-243-rua-matched-supervisors'))
import independent243 as large
from independent243 import base, get, pin, need


def choices(worker,items):
    if worker=='2b':
        bank = base.previous()
        for filename in ('pilot.json','rest.json.gz'):
            base.add(bank,get(base.HERE/filename))
    else:
        bank = large.bank('rest')[0]
    output = []
    for task,images in items:
        src = task['source']
        alt = {'tbd':'molmo','molmo':'tbd'}[src]
        texts = [base.prompt(task,s) for s in base.ORDERS]
        votes = []
        for h in texts:
            key = sha256(bytes.fromhex(h+''.join(images))).hexdigest()
            reply,worker_call = bank[key]
            need(reply['question']==key and worker_call['prompt']==h and worker_call['answer']==reply['answer'])
            votes.append(reply['answer'])
        votes.append(base.consensus(votes)[0])
        output.append((task['reset'],src,texts[0],
                       [{'HOLD':'hold','SAME':src,'SWITCH':alt}[w] for w in votes]))
    return output


def count(rows,per_source):
    groups = defaultdict(list)
    for reset,src,text,word in rows:
        groups[(src,text) if per_source else reset].append(word)
    same = [g for g in groups.values() if g.count(g[0])==len(g)]
    num = sum(len(g) for g in same)
    return dict(groups=len(groups),singletons=sum(len(g)==1 for g in groups.values()),
                variable_groups=len(groups)-len(same),variable_returns=len(rows)-num,fixed_returns=num,effects=None)


def verify(part):
    doc = get(HERE/(part+'.json'))
    plan = get(HERE.parent/'codex-202-rua-matched-retry'/'plan.json')
    initial = get(HERE.parent/'codex-201-rua-outcome-blind-holds'/'plan.json')
    need(pin(plan)==doc['pairing'] and pin(initial)==doc['anchors'] and doc['full_score'] is None and
         doc['new_episodes']==0 and doc['scheduled_starts']==68 and doc['part']==part)
    pairs = [(initial['anchors'][a['index']],a['rgb']) for a in plan['jobs'] if a['controller']=='a']
    need(len(pairs)==126 and set(doc['groups'])==({'screened'} if part=='pilot' else {'screened','outside_prior'}))
    for scope,group in doc['groups'].items():
        selected = pairs[:2] if part=='pilot' else pairs if scope=='screened' else [p for p in pairs if p[0]['prior_return'] is None]
        need(len(selected)==(2 if part=='pilot' else 126 if scope=='screened' else 114))
        for label in ('2b','8b'):
            data = choices(label,selected)
            result = group['workers'][label]
            need(group['distinct_instructions']==len({x[2] for x in data}) and result['starts']*2==result['returns']==len(data)
                 and result['branches'] is None and len(result['menus'])==7)
            for i,m in enumerate(base.NAMES+[base.RULE]):
                rows = [(reset,src,h,v[i]) for reset,src,h,v in data]
                histogram = Counter(x[-1] for x in rows)
                a,b = histogram['tbd'],histogram['molmo']
                expected = dict(invalid=0,allocation=dict(a=a,b=b,hold=histogram['hold']),calls=24*a+28*b,
                                controls=dict(source_instruction=count(rows,True),within_start=count(rows,False)))
                need(pin(result['menus'][m])==pin(expected))
    return pin(doc)


if __name__=='__main__':
    for group in ('pilot','full'):
        print(group,verify(group))
