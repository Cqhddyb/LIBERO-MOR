"""Necessary target test only: each A/B request at the same recorded start and layout."""
from collections import Counter
import json
import sys

from fixture148 import HERE,gate,digest

sys.path.insert(0,str(HERE.parent/'codex-146-supervision-exposure'))
import coverage146 as c

PRIOR = '003e112a10b7c8bc97048f69b806ebd16228b9db46401fe88d8eb45c1fcabba7'


def recount():
    prior = c.build()
    c.need(digest(prior)==PRIOR and prior==json.loads((c.HERE/'coverage.json').read_bytes()),'changed 146 ledger')
    _,training,_ = c.inputs()
    snapshots = {(v['arm'],v['seed'],s['step']):s for v in training['runs'] for s in v['snapshots']}
    groups = []
    for block in prior['blocks']:
        key = tuple(block['key'])
        arm,seed,step = key
        snap = snapshots[key]
        samples = c.replay_schedule(seed,step,arm[2:],snap)
        index = c.Stage(stage='dev-finetuning-030',weights=block['weights'],complete=True,samples=samples,
                        expected=step*16,evidence=digest([c.PINS,key,snap]))
        c.need(index.pin==block['stage'],'wrong stage')
        cells = Counter()
        for t,i,l in sorted({k[:3] for k in c.ev.val_keys()}):
            ab = [c.example((t,i,l,letter)) for letter in 'AB']
            status = gate.exposure(index,ab,weights=block['weights'])
            c.need(status==['observed','observed'],'changed evidence; do not infer eligibility')
            cells[l] += 1
        c.need(cells=={'original':30,'swapped':30},'unpaired validations')
        groups.append(dict(key=list(key),stage=index.pin,both_targets_supervised=dict(cells)))
    return dict(source=PRIOR,blocks=groups,screened_pairs=sum(sum(g['both_targets_supervised'].values())
             for g in groups),passed_target_screen=0,geometry_tested=False,unseen_target_sr=None,
             full_history='unknown',new_rollouts=0)


if __name__=='__main__':
    result = recount()
    raw = (json.dumps(result,sort_keys=True,separators=(',',':'))+'\n').encode()
    out = HERE/'screen.json'
    if sys.argv[1:]==['--publish']:
        with out.open('xb') as f:
            f.write(raw)
    c.need(out.read_bytes().replace(b'\r\n',b'\n')==raw,'receipt drift')
    print(digest(result),{k:v for k,v in result.items() if k!='blocks'})
