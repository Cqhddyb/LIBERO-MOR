"""Re-verify the paired live evidence, then check switch counts from raw events by index."""
from collections import Counter
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
PAIR = HERE.parent/'codex-311-rua-live-interface-pairs'
sys.path.insert(0,str(PAIR))
import audit311 as paired
from audit311 import pin, need, recount300 as raw
import vla_diag_rua_switch_test as sw

PRIOR = '345e9b79e9d6ee6f3a5debc1ac868d91eb103d5439ed3187d4320f6eca2b5919'


def recount(rows,ctrl,card):
    """No shared grouping code. Reevaluate all arms from ten-tick windows and carry events."""
    need(len(rows)==584 and len(ctrl)==1168 and card['ledger']==pin(rows),'not transfer')
    table = []
    for i,row in enumerate(rows):
        slot,i4 = divmod(i,4)
        dispatch,goal = divmod(i4,2)
        a,b = raw.GOALS[dispatch],raw.GOALS[goal]
        paths = ctrl[8*slot+4*dispatch:8*slot+4*dispatch+4]
        need(row['index']==16+i and all(r['ticket']['branch']==a and r['replay']==pin(r['physical'])
                                       for r in paths),'reordered control')
        arms = {r['ticket']['arm']:raw.physical(r,b) for r in paths}
        hold = arms['reroute_b' if dispatch!=goal else 'keep']
        retry = arms['both' if dispatch!=goal else 'regrasp_a']
        need(len({v['start'] for v in arms.values()})==1,'conflicting placements')
        doc = row['receipt']
        x = [d['value'] for d in doc['decisions']]
        branch = None
        if 'INVALID' not in x:
            same = (x[1]=='true')==(a=='ap-br')
            if x[0]=='false':
                branch = 'keep' if same else 'reroute_b'
            else:
                branch = 'regrasp_a' if same else 'both'
        need(doc['arm']==branch,'wrong measured continuation')
        table.append((hold,retry,x[0],len(x)==2 and x[1]==('true' if goal==0 else 'false'),arms.get(branch,{})))
    for m in raw.METRICS:
        score = card['outcomes'][m]
        choices = [(r[0][m],r[1][m]) for r in table]
        total = Counter(choices)
        need(score['paths']==dict(wait_only=total[True,False],retry_only=total[False,True],
                                  either=total[True,True],neither=total[False,False]) and
             score['finished']==sum(r[4].get(m,False) for r in table),'wrong path counts')
        for axis,pairs in [('fixed_instruction',[(0,2),(1,3)]),('fixed_images',[(0,1),(2,3)])]:
            side = score[axis]
            counts,wins,correct = Counter(),Counter(),Counter()
            for base in range(0,584,4):
                for j,k in pairs:
                    l,r = base+j,base+k
                    if table[l][0]['start']=='wrong_bin':
                        l,r = r,l
                    s,t = table[l],table[r]
                    labels = {s[0]['start'],t[0]['start']}
                    both = bool(s[4].get(m) and t[4].get(m))
                    if labels-{'ready','wrong_bin'}:
                        group = 'unresolved'
                    elif len(labels)<2:
                        group = 'same_state'
                    elif not all((any(choices[l]),any(choices[r]))):
                        group = 'missing_path'
                    elif choices[l]+choices[r]!=(True,False,False,True):
                        group = 'other_feasible'
                    else:
                        group = 'must_switch'
                        w,f = s[2]=='false',t[2]=='true'
                        correct.update(dict(wait_on_ready=w,retry_on_wrong=f,both_choices=w and f,
                                            both_routes=s[3] and t[3],both_finished=both,
                                            choices_routes_and_finishes=w and f and s[3] and t[3] and both))
                    counts[group] += 1
                    wins[group] += both
            required = side['required']
            n = counts['must_switch']
            need(side['pairs']==sum(counts.values())==292 and side['both_finished']==sum(wins.values()) and
                 all(item==dict(n=counts[k],both_finished=wins[k]) for k,item in side['groups'].items()) and
                 n==required['n'] and all(v==correct[k] and required['rates'][k]==(v/n if n else None)
                    for k,v in required['counts'].items()),'independent switch audit failed')


def audit():
    prior = paired.audit()
    need(pin(prior)==pin(json.loads((PAIR/'transfer-pairs.json').read_bytes()))==PRIOR,'prior drift')
    comparison = prior['comparison']
    left,_,ctrl = raw.inputs('transfer')
    right = paired.named.read('transfer.json.gz')['submission']['records']
    cards = {}
    for name,rows,side in [('boolean',left,'left'),('named',right,'right')]:
        card = sw.verified('transfer',rows)
        need(card['ledger']==comparison['rows'][side] and card['invalid_first']==0 and
             card['invalid_second']==1,'unaccounted participant')
        recount(rows,ctrl,card)
        for m,x in card['outcomes'].items():
            for key,value in [('total',x['finished']),('by_instruction',x['fixed_instruction']['both_finished']),
                              ('by_dispatch',x['fixed_images']['both_finished'])]:
                z = comparison[key][m]
                need(value==z['both']+z[side+'_only'],'different prior total')
        cards[name] = card
    need(cards['named']['controls']==cards['boolean']['controls'],'participant-specific opportunities')
    return dict(prior=PRIOR,participants=cards,new_rollouts=0,new_model_calls=0)


if __name__=='__main__':
    need(sys.argv[1:] in (['write'],['verify']),'expected write or verify')
    report = audit()
    file = HERE/'transfer.json'
    if sys.argv[1]=='write':
        with file.open('x',encoding='utf8',newline='\n') as stream:
            stream.write(json.dumps(report,indent=2,sort_keys=True,allow_nan=False)+'\n')
    need(pin(json.loads(file.read_bytes(),object_pairs_hook=sw.host.wire.strict_object))==pin(report),'changed card')
    print(pin(report))
    for name,card in report['participants'].items():
        print(name,sw.render(card))
