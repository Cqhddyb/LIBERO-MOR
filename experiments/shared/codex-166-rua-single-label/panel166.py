"""Single-label variant, paired one-to-one with the immutable dual-label menu."""
from collections import Counter
from copy import deepcopy
from functools import lru_cache
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'codex-164-rua-intent-format'))
import exam164 as old
from exam164 import p, encode, need, sha, skill, tree
from panel164 import parse

VERSION='living-single-label-v1'


def strip_column(mixed,info):
    first,mode,intent=info['first'],info['mode'],info['intent']
    prefix=mixed.rsplit('\n',5)[0]
    need(mixed==p.prompt(prefix,intent,first,mode),'unexpected mixed prompt')
    header={'name':'Tool name','button':'Button'}[mode]
    actions=p.order(first)
    labels='AB' if mode=='button' else [p.NAMES[a] for a in actions]
    lines=[f'{label}: {p.OPTIONS[a]}' for label,a in zip(labels,actions,strict=True)]
    return '\n'.join([mixed.rsplit('\n',4)[0],
                      f'Choose one action for the remaining 40 ticks. {header}: action.',*lines,p.END[mode]])


def build():
    base,texts=p.frozen()
    earlier=set(p.f.checked()[0]['inputs']) | set(base['inputs'])
    spec=dict(version=VERSION,physical=base['physical'],mixed=old.PIN,rows=deepcopy(base['rows']),
              inputs={},pilot=[],rest=[])
    visible={}
    for part in ('pilot','rest'):
        for key in old.keys(part):
            info=base['inputs'][key]
            text=strip_column(texts[key],info)
            new=tree.question_id(text,info['rgb'])
            need(new not in visible and new not in earlier,'repeated decision packet')
            visible[new]=text
            spec[part].append(new)
            spec['inputs'][new]=dict(info,mixed_key=key,prompt=sha(text.encode()))
            ref=spec['rows'][info['group']]['refs'][info['intent']][info['first']]
            need(ref[info['mode']]==key,'bad original link')
            ref[info['mode']]=new
    need(len(spec['pilot'])==8 and len(spec['rest'])==152,'wrong schedule')
    return spec,visible


@lru_cache(None)
def frozen():
    spec,texts=build()
    need(encode(spec)+b'\n'==skill.raw(HERE/'inputs.json'),'single-label roster drift')
    return spec,texts


def packet(k,images):
    return p.packet(k,images,frozen())


def score(answers):
    spec,_=frozen()
    need(type(answers) is dict and set(answers)==set(spec['inputs']),'incomplete or foreign submission')
    return dict(version=VERSION,roster=sha(encode(spec)),questions=len(answers),new_physical_trials=0,
                dev=p.panel(spec['rows'][:4],answers),transfer=p.panel(spec['rows'][4:],answers))


def compare(mixed,single):
    """Require both complete sets of canonical answers; pair on the observed packet, not rank."""
    p.score(mixed)
    score(single)
    spec,_=frozen()
    def changes(rows,mode,intents):
        counts=Counter()
        for row in rows:
            for intent in intents:
                for first in p.ACTIONS:
                    new=row['refs'][intent][first][mode]
                    key=spec['inputs'][new]['mixed_key']
                    a=p.choice(first,mode,mixed[key])
                    b=p.choice(first,mode,single[new])
                    counts['questions']+=1
                    good_a=a is not None and row['table'][a][intent]
                    good_b=b is not None and row['table'][b][intent]
                    for name,left,right in [('legal',a is not None,b is not None),('correct',good_a,good_b)]:
                        status=('both' if right else 'lost') if left else ('gained' if right else 'neither')
                        counts[name+'_'+status]+=1
                    counts['action_changed']+=int(a is not None and b is not None and a!=b)
        result=dict(questions=counts['questions'],action_changed=counts['action_changed'])
        for name in ('legal','correct'):
            result[name]={k:counts[name+'_'+k] for k in ('both','gained','lost','neither')}
        return result
    return {s:{mode:{'all':changes(rows,mode,p.INTENTS),
                     **{intent:changes(rows,mode,[intent]) for intent in p.INTENTS}} for mode in p.MODES}
            for s,rows in [('dev',spec['rows'][:4]),('transfer',spec['rows'][4:])]}


if __name__=='__main__':
    if sys.argv[1:]==['--freeze']:
        tree.save(HERE/'inputs.json',build()[0])
    print(sha(encode(frozen()[0])))
