"""Recount directly from tick sets and ordered A-D logits, without the primary scorer's labels."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import exam290 as e
from exam290 import api,require,pin


def labels(streams,user):
    free = set(range(560))
    for seq in streams['fingers'].values():
        free -= {i for i,c in enumerate(seq) if int(c)}
    hit = {name:free & {i for i,c in enumerate(seq) if int(c)%2} for name,seq in streams['atoms'].items()}
    mid = set(range(270,280))
    which = [k for k in ('ap','ar') if mid<=hit[k]]
    state = 'unconfirmed' if len(which)!=1 else ('ready' if which[0]==user[:2] else 'wrong_bin')
    strict = set(range(550,560))<=hit[user[:2]]&hit[user[-2:]]
    return state,strict


def recount(items,doc,summary):
    score = {c['question']:c['logits'] for c in doc['calls']}
    all_ids = set()
    for arm in ('fresh','before_release','reset'):
        across = []
        for alias in ('forward','reversed'):
            report = summary['menus'][alias][arm]
            opts = ('continue','misplaced','neither','review')
            if alias=='reversed':
                opts = opts[::-1]
            outcomes = {}
            for i in range(0,len(items),2):
                for r,_,_ in items[i:i+2]:
                    for branch,views,obs in items[i:i+2]:
                        k = (r['slot'],r['goal'],branch['goal'])
                        rgb = {'fresh':views['views'][1]['rgb'],'before_release':views['views'][0]['rgb'],
                               'reset':branch['rgb'][1]}[arm]
                        key = api.v.question(api.prompt(r['instruction'],alias),rgb)
                        all_ids.add(key)
                        v = score[key]
                        reply = opts[v.index(max(v))] if v.count(max(v))==1 else 'invalid'
                        outcomes[k] = labels(obs,r['goal'])+(reply,)
            for state,group in report['matrix'].items():
                for response,total in group.items():
                    require(sum((s,a)==(state,response) for s,_,a in outcomes.values())==total,'different matrix')
            for state,group in report['terminal'].items():
                for response,total in group.items():
                    require(sum((t,a)==(state=='strict',response) for _,t,a in outcomes.values())==total,
                            'different continuation count')
            passed = {k for k,(s,_,a) in outcomes.items() if (s,a) in (('ready','continue'),('wrong_bin','misplaced'))}
            require(len(outcomes)==report['n'] and len(passed)==report['correct'],'different count')
            ids = {'decisions':passed}
            for axis,index in [('instruction',1),('placement',2)]:
                groups = {}
                for k in outcomes:
                    groups.setdefault((k[0],k[index]),set()).add(k)
                valid = {g for g,keys in groups.items() if {outcomes[k][0] for k in keys}=={'ready','wrong_bin'}}
                ids[axis] = {g for g in valid if groups[g]<=passed}
                require(report[axis]==dict(total=len(groups),eligible=len(valid),both=len(ids[axis])),'pair mismatch')
            ids['squares'] = {s for s,_,_ in outcomes if sum(k[0]==s for k in passed)==4}
            require(report['squares']['all_four']==len(ids['squares']),'different square count')
            across.append(ids)
        require(summary['correct_under_both_menus'][arm]=={k:len(across[0][k]&across[1][k]) for k in across[0]},
                'different cross-menu consistency')
    require(all_ids==set(score) and len(score)==len(doc['calls']),'wrong question log')
