"""Read only the camera and prompt commitments. The counterfactual changes no actual state."""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent/'codex-296-rua-explicit-recovery'), str(HERE.parents[2]/'scripts')]
import exam296 as x
from exam296 import pin, read, dump, require
from vla_diag_rua_return_camera import Boundary,Commitment

CARD = 'b253f53007fe4e65598fc235271ed746d78e3b26a8b1b680a2a06567babf2dbe'
PANEL = '855dd480175e88cb0e03c402e5f08616f7874ff8a1d734665bc06a685f999e43'
GOALS = ('ap-br','ar-bp')
RULES = dict(verified=(0,1),first_wins=(0,0),second_wins=(1,1),exchanged=(1,0))


def camera(ref, record):
    # Simulated session/previous grant IDs for a read-only join, not attested live tokens.
    t = record['ticket']
    sample = record['views'][1]
    key = Boundary(pin(['paired-reset',ref['slot'],ref['rgb'][1]]), t['token'], sample['tick'], sample['before'],
                   t['source']['prefix'],'supervisor',pin(['front','wrist','unmasked',record['engine']]))
    require(key.tick == 280 and sample['rgb']==sample['repeat'], 'off-clock capture')
    return Commitment(key,tuple(sample['rgb']))


def links(phase):
    original = read(x.HERE/'panel.json')
    require(pin(original)==PANEL, 'different original schedule')
    verified,items = x.frames.panel(phase)
    spec,ids = x.panels()[phase]
    require(verified['receipts']==original[phase]['roster'] and pin(spec)==original[phase]['order'],'unsealed input')
    catalog = {q['key']:q for q in spec['requests']}
    result = {}
    for i in range(0,len(items),2):
        pair = items[i:i+2]
        commits = [camera(r,row) for r,row,_ in pair]
        a,b = commits
        require(a.origin.session==b.origin.session and a.origin.previous_grant!=b.origin.previous_grant and
                a.origin.applied_chain!=b.origin.applied_chain and a.origin.state!=b.origin.state and
                all(k!=v for k,v in zip(a.ordered_rgb,b.ordered_rgb,strict=True)), 'non-distinct hand-backs')
        require(tuple(r['goal'] for r,_,_ in pair)==GOALS, 'unregistered order')
        for r,_,_ in pair:
            for m in range(4):
                key = r['slot'],r['goal'],m
                left,right = [ids[r['slot'],r['goal'],g,m,'fresh'] for g in GOALS]
                require(key not in result and left!=right and catalog[left]['text']==catalog[right]['text']==
                        x.h.prompt(r['instruction'],m), 'changed prompt or duplicate placement')
                for question,stamp in zip((left,right),commits,strict=True):
                    require(tuple(catalog[question]['images'])==stamp.ordered_rgb, 'unexpected camera source')
                result[key] = left,right
    require(len({q for pair in result.values() for q in pair})==2*len(result)==len(items)*8,'ambiguous answers')
    return result


def freeze():
    out = dict(parent=CARD,inputs=PANEL,positions=list(GOALS),rules={k:list(v) for k,v in RULES.items()})
    for phase in x.PHASES:
        queries = links(phase)
        out[phase] = dict(mapping=pin(sorted(queries.items())), starts=len(queries)//8,
                          references_per_order=len(queries)//2, distinct_questions=len(queries)*2)
    return out


if __name__=='__main__':
    result = freeze()
    require(pin(read(x.HERE/'card.json'))==CARD,'different parent')
    if sys.argv[1:]==['--write']:
        (HERE/'plan.json').open('xb').write(dump(result)+b'\n')
    require(result==read(HERE/'plan.json'),'input drift')
    print(pin(result),result)
